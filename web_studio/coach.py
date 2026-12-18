"""Adapt the local task catalog and confirmed evidence to the offline engine."""
from dataclasses import dataclass
from datetime import date
from functools import partial
from typing import Callable

from adaptive_engine.engine import (
    BankRow, ErrorRow, EvidenceRow, PracticeRow, Settings, build_evidence_view,
    coach_route, compute_error_derived, from_serial, phase_label, serial,
)
from .assessment import assess_agreement, assess_qw1
from .drills import DRILLS
from .headings import HEADING_SETS
from .reading import KINDS, SETS, ReadingSet
from .writing import ESSAYS, Essay

TASK = 'QW1'
MODE = '15 menit'
FOCUS = 'Writing'
DEMO_DATE = date(2026, 12, 5)
LIMIT_MINUTES = 10
PROMPT = (
    'In English, write three present-simple sentences about working from home. '
    'Start one with “One employee…”, one with “Many employees…”, and one with '
    '“Working from home…”. Use a main verb in each. Send three sentences and '
    'elapsed time in chat. Exit check: subject–verb agreement in all three. '
    'Not a Task 2 diagnostic.'
)
NEXT_PROMPT = (
    'Without notes, write three new present-simple sentences about sharing bicycles. '
    'Begin with “One rider…”, “Many riders…”, and “Sharing bicycles…”. '
    'Use a main verb in each. Original practice, not official; not tracked in this version.'
)
RULE = ErrorRow('G-01', FOCUS, 'Subject–verb agreement')
SETTINGS = Settings(exam_date=serial(date(2027, 1, 10)))


@dataclass(frozen=True)
class Task:
    bank: BankRow
    prompt: str
    minutes: int
    stage: str
    assess: Callable[[str], dict]
    next_prompt: str = ''
    rule_id: str | None = None
    reading: ReadingSet | None = None
    essay: Essay | None = None


def _followup(task_id, topic, starters, target):
    instruction = {
        'lexical': 'Use a main verb without an auxiliary in at least one sentence.',
        'auxiliary': 'Use an auxiliary, a modal, or a form of be in at least one sentence.',
        'mixed': 'Use a main verb without an auxiliary in one sentence, and an auxiliary, a modal, or a form of be in another.',
    }[target]
    prompt = (f'Without notes or help, write three separate present-simple sentences about {topic}. '
              f'Begin with “{starters[0]}…”, “{starters[1]}…”, and “{starters[2]}…”. '
              f'{instruction} Original practice, not official.')
    return Task(BankRow(task_id, FOCUS, 'Quick 15'), prompt, 10, 'Transfer',
                partial(assess_agreement, starters=starters, require_auxiliary=target != 'lexical',
                        require_lexical=target != 'auxiliary'), rule_id=RULE.rule_id)


TASKS = {
    TASK: Task(BankRow(TASK, FOCUS, 'Quick 15'), PROMPT, LIMIT_MINUTES, 'Review', assess_qw1, NEXT_PROMPT, RULE.rule_id),
    'QW1-V1': _followup('QW1-V1', 'commuting by bicycle', ('One rider', 'Many riders', 'Cycling to work'), 'lexical'),
    'QW1-V2': _followup('QW1-V2', 'using a library', ('One student', 'Many students', 'Studying at the library'), 'lexical'),
    'QW1-A1': _followup('QW1-A1', 'sharing office desks', ('One coworker', 'Many coworkers', 'Sharing desks'), 'auxiliary'),
    'QW1-A2': _followup('QW1-A2', 'planning meals', ('One cook', 'Many cooks', 'Planning meals'), 'auxiliary'),
    'QW1-M': _followup('QW1-M', 'taking the bus', ('One passenger', 'Many passengers', 'Taking the bus'), 'mixed'),
    **{code: Task(BankRow(code, 'Reading', 'Quick 15'), 'Read the passage and answer the nine questions. Original practice, not an official test.',
                  12, 'Timed', material.assess, reading=material) for code, material in SETS.items()},
    **{code: Task(BankRow(code, 'Reading', 'Quick 15'),
                  'Choose the heading that covers the whole paragraph. Two headings are not used. Work without notes or help. Original practice, not an official test.',
                  8, 'Timed', material.assess, reading=material) for code, material in HEADING_SETS.items()},
    **{code: Task(BankRow(code, FOCUS, f'Task {essay.number}'), essay.prompt, essay.minutes, 'Timed',
                  essay.assess, essay=essay) for code, essay in ESSAYS.items()},
    **{code: Task(BankRow(code, FOCUS, 'Quick 15'), drill.instruction(), 3, 'Review', drill.assess)
       for code, drill in DRILLS.items()},
}
TRACKS = {
    'lexical': (('QW1-V1', 'QW1-V2'), 'Latih bentuk kata kerja utama dengan subjek tunggal dan jamak.'),
    'auxiliary': (('QW1-A1', 'QW1-A2'), 'Latih auxiliary/modal dan bentuk kata kerja setelahnya.'),
    'mixed': (('QW1-M',), 'Uji pola kata kerja utama dan auxiliary bersama pada prompt baru.'),
    'baseline': (('QW1-V1', 'QW1-V2'), 'Coba pola sederhana dengan prompt baru; belum ada hasil yang mendukung kenaikan tingkat.'),
}


def _catalog(records, tasks):
    """Filter the bank by the latest confirmed result; the engine still selects the unused prompt."""
    if TASK not in tasks:
        return list(tasks), ''
    if not records:
        return [TASK], ''
    review = records[0]['review']
    feedback = review['feedback']
    issue = feedback.get('issue') or {}
    if feedback.get('method') == 'deterministic' and feedback['status'] == 'Correct':
        return TRACKS['mixed']
    if (feedback.get('method', 'deterministic') == 'deterministic'
            and any(item['outcome'] in {'Observed', 'Transfer miss'} for item in review['evidence'])):
        return TRACKS.get(issue.get('pattern', ''), TRACKS['lexical'])
    return TRACKS['baseline']


def practice_rows(records):
    return [PracticeRow(serial(date.fromisoformat(r['study_date'])), r['skill'], r['stage'],
                        r['id'], (r['seconds'] + 59) // 60, r['task']) for r in records]


def _rule_state(today, practice, evidence):
    inputs = [EvidenceRow(row['id'], row['rule_id'], row['outcome'], row['quote'])
              for row in evidence]
    view = build_evidence_view(practice, [RULE], inputs, serial(today))
    return compute_error_derived([RULE], view, serial(today), SETTINGS)


def lifecycle(today, records, evidence):
    state = _rule_state(today, practice_rows(records), evidence)[0]
    return {'status': state.status, 'passes': state.pass_count,
            'due': from_serial(state.due_serial).isoformat() if state.due_serial else None}


def availability(today, task):
    phase = phase_label(today, SETTINGS)
    return phase != 'Exam day' and not (task.minutes > 10 and phase.endswith('Closing'))


def _heading_route(reading, tasks, used_drills, *, forced):
    latest = reading[0] if reading else None
    feedback = latest['review']['feedback'].get('reading', {}) if latest else {}
    misses = [str(item['id']) for item in feedback.get('items', ())
              if item.get('kind_id') == 'heading' and item.get('outcome') == 'Answer mismatch']
    completed_drill = latest is not None and latest['task'] in HEADING_SETS and bool(feedback)
    if not (forced or misses or completed_drill):
        return None, ''
    seen = set(used_drills) | {record['task'] for record in reading}
    fresh = next((code for code in HEADING_SETS if code in tasks and code not in seen), None)
    if not fresh:
        return None, ''
    if completed_drill:
        reason = (f"{latest['task']}: {feedback['correct']}/{feedback['total']} heading benar. "
                  'Pada sesi berikutnya, uji strategi yang sama pada bacaan baru tanpa membuka pembahasan. '
                  'Satu hasil bukan bukti penguasaan atau band.')
    elif latest and misses:
        reason = (f"{latest['task']}: pilihan heading pada soal {', '.join(misses)} tidak cocok dengan kunci. "
                  'Latih cara membedakan gagasan utama dari detail pendukung pada bacaan baru.')
    else:
        reason = 'Latihan khusus Matching Headings: cocokkan setiap judul dengan gagasan utama, bukan hanya satu detail.'
    return fresh, reason


def recommend(today, records, evidence, tasks=TASKS, focus='Writing', used_drills=()):
    practice = practice_rows(records)
    rules = _rule_state(today, practice, evidence)
    phase = phase_label(today, SETTINGS)
    result = {'phase': phase, 'date': today.isoformat(), 'task': None, 'reason': ''}
    if phase == 'Exam day':
        result['reason'] = 'Latihan ditutup pada dan setelah tanggal ujian yang dikonfigurasi (10 Januari 2027). Riwayat tetap tersedia.'
        return result
    writing = [record for record in records if record['skill'] == FOCUS and not tasks[record['task']].essay and record['task'] not in DRILLS]
    eligible, direction = _catalog(writing, tasks)
    route = coach_route(MODE, FOCUS, practice, rules, [tasks[key].bank for key in eligible if key in tasks])
    if focus in ('G-01', 'R-01'):
        prefix = focus.replace('-', '') + '-'
        bank = [task.bank for code, task in tasks.items() if code in DRILLS and code.startswith(prefix) and code not in used_drills]
        route = coach_route(MODE, FOCUS, practice, rules, bank)
        if not route.task_id:
            result['reason'] = 'Tidak ada prompt baru dalam bank ini. Tinjau jawaban lama atau ubah fokus; latihan ini bukan bukti transfer.'
            return result
        direction = f'{focus} · Latihan berkunci, bukan penilaian esai atau bukti transfer.'
    if focus in ('Task 1', 'Task 2'):
        bank = [t.bank for t in tasks.values() if t.essay and t.bank.category == focus and availability(today, t)]
        route = coach_route('Fokus skill', FOCUS, practice, rules, bank)
        if not route.task_id:
            result['reason'] = ('Pada fase penutupan hanya tersedia latihan ringan.' if phase.endswith('Closing') else
                                f'Prompt Writing {focus} lokal sudah selesai. Band tetap belum terukur; periksa catatan dan revisi di Riwayat.')
            return result
        direction = f'Latihan Academic Writing {focus}: tulis secara mandiri. Pemeriksaan lokal tidak memberi band.'
    selected = None
    if focus in ('Reading', 'Headings') or (focus == 'Auto' and not route.task_id):
        reading = [record for record in records if record['skill'] == 'Reading']
        selected, headings_reason = _heading_route(reading, tasks, used_drills, forced=focus == 'Headings')
        if selected:
            direction = headings_reason
        elif focus == 'Headings':
            result['reason'] = 'Tidak ada bacaan Matching Headings baru. Tinjau pembahasan di Riwayat atau ubah fokus; jangan anggap pengulangan sebagai tes baru.'
            return result
        else:
            previous = reading[0]['review']['feedback'].get('reading', {}) if reading else {}
            emphasis = KINDS.get(previous.get('focus', ''))
            route = coach_route(MODE, 'Reading', practice, rules, [t.bank for code, t in tasks.items()
                                if t.reading and code not in HEADING_SETS and availability(today, t)])
            if not route.task_id:
                result['reason'] = 'Tidak ada set Reading campuran yang cocok untuk sesi ini. Tinjau Riwayat atau pilih fokus Matching Headings.'
                return result
            direction = (f'Prompt baru untuk menguji ulang {emphasis}, tipe yang meleset pada set terakhir.' if emphasis
                         else 'Ukur akurasi pada set Reading baru. Ini latihan singkat, bukan band atau mock IELTS.')
    code = selected or route.task_id
    if not code or code not in tasks:
        result['reason'] = 'Belum ada prompt baru untuk jalur ini. Tinjau catatan G-01 di Riwayat; aplikasi tidak menyatakan penguasaan.'
        return result
    task = tasks[code]
    rule = ' untuk G-01 (subject–verb agreement)' if task.rule_id == RULE.rule_id else ''
    result.update(task=code, prompt=task.prompt, minutes=task.minutes, direction=direction,
                  skill=task.bank.skill, title=(DRILLS[code].title if code in DRILLS else
                                               task.reading.title if task.reading else task.essay.title if task.essay else 'Subject–verb agreement'),
                  reason=direction or f'Fokus Writing + sesi 15 menit: {code} adalah latihan singkat{rule} yang belum tercatat di riwayat lokal.')
    return result
