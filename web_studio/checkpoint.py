"""Deterministic checkpoint from a local SQLite copy and a value-only Sheet snapshot.

No network, no essay text in output, no band computation, no database migration.
"""
from argparse import ArgumentParser
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import sqlite3

from .coach import TASKS, lifecycle

CHECKPOINT = date(2026, 12, 10)
JAKARTA = timezone(timedelta(hours=7))
SKILLS = ('Listening', 'Reading', 'Writing', 'Speaking')
NOT_MEASURED = 'not measured'


def sqlite_snapshot(path, through):
    if path.name == 'demo.sqlite3':
        raise ValueError('The checkpoint requires the normal practice DB, not the demo DB.')
    with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)) as conn:
        version = conn.execute('PRAGMA user_version').fetchone()[0]
        if version not in (1, 2, 3, 4):
            raise ValueError('Unsupported SQLite version for checkpoint.')
        raw = conn.execute("SELECT id, task_id, study_date, seconds, review, confirmed_at FROM attempts "
                           "WHERE state='confirmed' AND study_date<=? ORDER BY study_date DESC, confirmed_at DESC, id", (through.isoformat(),)).fetchall()
    attempts, evidence = [], []
    for ident, task_id, day, seconds, payload, confirmed in raw:
        if not confirmed:
            continue
        stamp = datetime.fromisoformat(confirmed)
        if stamp.tzinfo is None or stamp.astimezone(JAKARTA).date() > through:
            continue
        task = TASKS.get(task_id)
        if task is None:
            raise ValueError(f'Unknown task ID in confirmed SQLite history: {task_id}')
        review = json.loads(payload)
        marked = review['feedback'].get('reading') or {}
        essay = review['feedback'].get('essay') or {}
        attempts.append({'id': ident, 'task': task_id, 'date': day, 'study_date': day, 'seconds': seconds,
                         'skill': task.bank.skill, 'stage': task.stage, 'correct': marked.get('correct'),
                         'attempted': marked.get('total'), 'words': essay.get('words')})
        evidence.extend({**item, 'id': ident, 'date': day, 'rule_id': item.get('rule_id', task.rule_id)} for item in review['evidence'])
    rule = lifecycle(through, [a for a in attempts if type(a['seconds']) is int], evidence)
    latest_setback = max((e['date'] for e in evidence if e['rule_id'] == 'G-01' and e['outcome'] in ('Observed', 'Transfer miss')), default=None)
    return {'through': through.isoformat(), 'schema': version, 'attempts': attempts, 'rule': {**rule, 'setback': latest_setback}}


def _raw(attempt):
    correct, attempted = attempt.get('correct'), attempt.get('attempted')
    return f'{correct}/{attempted}' if type(correct) is int and type(attempted) is int and 0 < attempted and 0 <= correct <= attempted else None


def _recent(attempts, predicate):
    return max((a for a in attempts if predicate(a)), key=lambda a: (a['date'], a['id']), default=None)


def _attempt_line(attempt):
    if not attempt:
        return NOT_MEASURED
    outcome = _raw(attempt)
    if outcome is None and attempt.get('words') is not None:
        outcome = f"{attempt['words']} words; no criterion estimate"
    duration = attempt.get('seconds')
    duration = f'{duration} s' if duration is not None else NOT_MEASURED
    return f"{attempt['date']} · {attempt['task']} · {attempt['stage']} · {outcome or NOT_MEASURED} · time {duration}"


def render(sheet, local, cut=CHECKPOINT):
    if sheet.get('version') != 1:
        raise ValueError('Unsupported Sheet snapshot format.')
    sheet_day = date.fromisoformat(sheet['as_of'])
    if sheet_day > cut:
        raise ValueError('A later Sheet snapshot cannot reproduce historically derived rule status. Use an as-of snapshot.')
    through = min(sheet_day, cut)
    if local is not None and date.fromisoformat(local['through']) > cut:
        raise ValueError('SQLite observation exceeds checkpoint cutoff.')
    sheet_attempts = [a for a in sheet['attempts'] if date.fromisoformat(a['date']) <= through]
    local_attempts = local['attempts'] if local is not None else []
    local_complete = local and date.fromisoformat(local['through']) >= cut
    heading = 'Checkpoint' if sheet_day >= cut and local_complete else 'Checkpoint preview — incomplete inputs'
    lines = [f'# IELTS Academic · {cut:%d %b %Y} · {heading}', '', f'Sheet: owner-only read-only snapshot through **{sheet_day} WIB**.',
             f"SQLite: confirmed rows only through **{local['through']} WIB** (schema {local['schema']})." if local is not None else
             '**SQLite not available:** daily Foundation database is on the learner’s PC; absent data does not mean zero practice.',
             'Sources are shown separately, not summed. Sheet raw section results are historical, not an official score or cutoff-day trend.', '',
             '| Skill | Historical Sheet evidence | Confirmed SQLite evidence | Strength / limitation |', '|---|---|---|---|']
    for skill in SKILLS:
        s = [a for a in sheet_attempts if a['skill'] == skill]
        l = [a for a in local_attempts if a['skill'] == skill]
        raw = _recent(s, lambda a: a['stage'] == 'Mock' and a.get('attempted') == 40 and _raw(a) is not None)
        short = _recent(s, lambda a: a['stage'] != 'Mock' and _raw(a) is not None)
        latest = _recent(s, lambda _: True)
        if skill == 'Speaking':
            historic = NOT_MEASURED
            sqlite_info = NOT_MEASURED
            strength = 'No verified Speaking sample; pronunciation not assessed.'
        else:
            historic = _attempt_line(raw or latest)
            if raw and short:
                historic += '<br>Short practice (separate): ' + _attempt_line(short)
            sqlite_info = (f"{len(l)} confirmed · {_attempt_line(_recent(l, lambda _: True))}" if l else
                           'No confirmed row in supplied copy' if local is not None else NOT_MEASURED)
            strength = ('One learner-reported full section; comparable trend not measured.' if raw else
                        'Task/drill evidence only; criterion performance not measured.' if latest or l else NOT_MEASURED)
        lines.append(f'| {skill} | {historic} | {sqlite_info} | {strength} |')
    lines.extend(['', '## Active rules and setbacks', ''])
    active = [r for r in sheet['rules'] if r['state'].casefold() != 'cleared']
    for r in sorted(active, key=lambda item: (-(item.get('priority') or 0), item['id'])):
        lines.append(f"- **{r['id']}** — {r['label']}. Sheet state: {r['state']}; qualifying passes: {r['passes']}; "
                     f"miss/observed attempts: {r['misses']}; last setback: {r['setback'] or NOT_MEASURED}; due: {r['due'] or NOT_MEASURED}.")
    if not active:
        lines.append('- No active rule in the supplied Sheet snapshot.')
    if local is not None:
        r = local['rule']
        lines.append(f"- **G-01, SQLite separately:** {r['status']}; qualifying passes: {r['passes']}; last setback: {r['setback'] or NOT_MEASURED}.")
    lines.extend(['', '## Remaining priorities', '',
                  f"1. **Writing:** follow Coach’s verified Sheet recommendation `{sheet['coach_task'] or NOT_MEASURED}`. "
                  'Retest G-01 on a fresh closed-book prompt; check R-01 group → mechanism → result in separate original prose. Same-prompt edits are repair, not transfer.',
                  '2. **Speaking:** obtain one timed, unrehearsed sample before claiming progress or a score.',
                  '3. **Reading/Listening:** use fresh timed full sections under comparable conditions before inferring a trend. For Reading, prioritise Matching Headings.',
                  '', '**Overall band and readiness: not measured.** No Sheet writes or cross-source score conversion.', ''])
    return '\n'.join(lines)


def main():
    parser = ArgumentParser(description='Generate a local IELTS checkpoint. No network or writes to SQLite.')
    parser.add_argument('--sheet-snapshot', type=Path, required=True)
    parser.add_argument('--db', type=Path, help='Stopped-app copy of the real Foundation / Studio database; omit if unavailable')
    parser.add_argument('--through', type=date.fromisoformat, default=datetime.now(JAKARTA).date())
    parser.add_argument('--output', type=Path, help='Write a new local Markdown file; never overwrite a report')
    args = parser.parse_args()
    sheet = json.loads(args.sheet_snapshot.read_text(encoding='utf-8'))
    local = sqlite_snapshot(args.db, min(args.through, CHECKPOINT)) if args.db else None
    report = render(sheet, local)
    if args.output:
        with args.output.open('x', encoding='utf-8', newline='\n') as handle:
            handle.write(report)
    else:
        print(report, end='')


if __name__ == '__main__':
    main()
