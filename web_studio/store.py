"""Local attempt transitions. A single SQLite transaction owns each mutation."""
from contextlib import closing, contextmanager
from collections import Counter
from datetime import datetime, timezone
import json
import logging
import os
from pathlib import Path
import sqlite3
from threading import Lock
from uuid import uuid4

from .coach import TASKS, availability, lifecycle, recommend
from .drills import DRILLS
from .model_feedback import UNAVAILABLE
from .quota import QuotaStop, REASONS
from .schema import SCHEMA_VERSION, migrate
from .tutor import daily_plan
from .writing import measurements

PREFERENCES = {'theme': 'dark', 'focus': 'Writing', 'target': '6.5', 'minutes': '15'}
OPTIONS = {'theme': {'dark', 'light', 'system'}, 'focus': {'Guided', 'Writing', 'Reading', 'Headings', 'Auto', 'Task 1', 'Task 2', 'G-01', 'R-01'},
           'target': {str(n / 2) for n in range(2, 19)}, 'minutes': {'10', '15', '25', '45', '60'}}


class Problem(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def text(value, limit, label):
    if not isinstance(value, str) or len(value) > limit or '\0' in value or any(0xD800 <= ord(c) <= 0xDFFF for c in value):
        raise Problem(f'{label} tidak valid (maks. {limit} karakter).')
    return value


def seconds(value, *, draft=False):
    if draft and value in ('', None):
        return None
    if isinstance(value, str) and value.isascii() and value.isdecimal() and len(value) <= 5:
        value = int(value)
    if type(value) is not int or not 1 <= value <= 36000:
        raise Problem('Masukkan waktu aktual dalam detik bulat (1–36000).')
    return value


class Store:
    def __init__(self, path, clock, tasks=None, *, evaluator=None, default_focus='Writing'):
        self.path = Path(path)
        self.clock = clock
        self.default_focus = default_focus
        self.tasks = TASKS if tasks is None else tasks
        self.evaluator = evaluator or (lambda task_id, answer: self.tasks[task_id].assess(answer))
        self._evaluation_scope = 'guarded' if getattr(self.evaluator, 'guarded', False) else 'local'
        self._evaluation_lock = Lock()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.db(write=True) as conn:
            version = conn.execute('PRAGMA user_version').fetchone()[0]
            if version < SCHEMA_VERSION and conn.execute("SELECT 1 FROM sqlite_master WHERE name='attempts' AND type='table'").fetchone():
                self._backup(version)
            migrate(conn)

    def _backup(self, version):
        directory = self.path.parent / 'backups'
        directory.mkdir(mode=0o700, exist_ok=True)
        name = directory / f'{self.path.stem}-before-v{version}-to-v{SCHEMA_VERSION}-{uuid4().hex}.sqlite3'
        os.close(os.open(name, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        with self.db() as source, closing(sqlite3.connect(name)) as backup:
            source.backup(backup)
            if backup.execute('PRAGMA integrity_check').fetchone() != ('ok',) or backup.execute('PRAGMA user_version').fetchone() != (version,):
                raise sqlite3.DatabaseError('Pre-migration backup verification failed')

    @contextmanager
    def db(self, *, write=False):
        conn = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
            yield conn
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _view(self, row):
        record = dict(row)
        record['review'] = json.loads(record['review']) if record['review'] else None
        task = self.tasks[row['task_id']]
        record.update(task=row['task_id'], skill=task.bank.skill, stage=task.stage,
                      prompt=task.prompt, minutes=task.minutes)
        if task.reading and row['state'] == 'draft':
            record['reading_input'] = task.reading.public()
        if task.reading and record['review'] is not None:
            record['reading_passage'] = {'title': task.reading.title, 'paragraphs': task.reading.public()['paragraphs']}
        if task.essay:
            record['essay_input'] = task.essay.public()
        if row['task_id'] in DRILLS:
            record['keyed_drill'] = True
        return record

    def _confirmed(self, conn):
        rows = conn.execute("SELECT * FROM attempts WHERE state='confirmed' ORDER BY confirmed_at DESC, rowid DESC")
        return [self._view(row) for row in rows]

    def _evidence(self, records):
        return [{**item, 'id': row['id'], 'rule_id': item.get('rule_id', self.tasks[row['task']].rule_id)}
                for row in records for item in row['review']['evidence']]

    def _preferences(self, conn):
        return (PREFERENCES | {'focus': self.default_focus}) | dict(conn.execute('SELECT name, value FROM preferences'))

    @staticmethod
    def _used_drills(conn):
        return {code for (code,) in conn.execute("""SELECT DISTINCT task_id FROM attempts
                 WHERE task_id LIKE 'G01-%' OR task_id LIKE 'R01-%'
                    OR (task_id LIKE 'MH-%' AND state IN ('confirmed','skipped'))""")}

    def _plan(self, today, records, evidence, preferences, used, seen):
        if preferences['focus'] == 'Guided':
            return daily_plan(today, records, evidence, self.tasks, seen, int(preferences['minutes']))
        return recommend(today, records, evidence, self.tasks, preferences['focus'], used)

    @staticmethod
    def _seen(conn):
        return {code for (code,) in conn.execute("SELECT DISTINCT task_id FROM attempts WHERE state IN ('confirmed','skipped')")}

    def set_preferences(self, payload):
        if not payload or not payload.keys() <= OPTIONS.keys() or any(
            not isinstance(value, str) or value not in OPTIONS[key] for key, value in payload.items()
        ):
            raise Problem('Pengaturan tidak valid.')
        with self.db(write=True) as conn:
            if ('focus' in payload and payload['focus'] != self._preferences(conn)['focus'] and
                    conn.execute("SELECT 1 FROM attempts WHERE state IN ('draft','reviewed') LIMIT 1").fetchone()):
                raise Problem('Selesaikan atau lewati sesi yang masih terbuka sebelum mengganti fokus.', 409)
            conn.executemany('INSERT INTO preferences VALUES (?,?) ON CONFLICT(name) DO UPDATE SET value=excluded.value',
                             [(key, value) for key, value in payload.items()])

    def overview(self):
        with self.db() as conn:
            records = self._confirmed(conn)
            pending = conn.execute("SELECT * FROM attempts WHERE state IN ('draft','reviewed')").fetchone()
            job = conn.execute('SELECT reason, scope FROM evaluation_queue WHERE attempt_id=?', (pending['id'],)).fetchone() if pending else None
            receipt = conn.execute('SELECT tag FROM draft_receipts WHERE attempt_id=?', (pending['id'],)).fetchone() if pending and pending['state'] == 'draft' else None
            hold = conn.execute('SELECT reason FROM evaluation_gate WHERE id=1').fetchone()
            preferences = self._preferences(conn)
            used_drills = self._used_drills(conn)
            seen = self._seen(conn)
        today = self.clock()
        evidence = self._evidence(records)
        active = self._view(pending) if pending else None
        if active and receipt:
            active['draft_receipt'] = receipt['tag']
        if active and job:
            reason = hold['reason'] if hold and job['scope'] == 'guarded' else job['reason']
            if job['scope'] != self._evaluation_scope and reason not in REASONS:
                reason = 'route_disabled'
            active.update(state='pending', evaluation={'status': 'pending', 'reason': reason})
        return {'coach': self._plan(today, records, evidence, preferences, used_drills, seen), 'history': records,
                'active': active,
                'rule': lifecycle(today, records, evidence), 'preferences': preferences,
                'progress': _progress(today, records)}

    def start(self):
        with self.db(write=True) as conn:
            pending = conn.execute("SELECT id FROM attempts WHERE state IN ('draft','reviewed')").fetchone()
            if pending:
                return
            today = self.clock()
            records = self._confirmed(conn)
            task_id = self._plan(today, records, self._evidence(records), self._preferences(conn), self._used_drills(conn), self._seen(conn))['task']
            if not task_id:
                raise Problem('Tidak ada tugas baru untuk fokus ini.', 409)
            conn.execute("INSERT INTO attempts (id, study_date, task_id, state) VALUES (?,?,?,'draft')",
                         (uuid4().hex, today.isoformat(), task_id))

    def _preview(self, conn, row, today, elapsed, review):
        # Preview the same bank selection that would result from accepting this proposal.
        original = self._view(row)
        proposed = {**original, 'seconds': elapsed, 'review': review}
        records = [proposed, *self._confirmed(conn)]
        plan = self._plan(today, records, self._evidence(records), self._preferences(conn), self._used_drills(conn), self._seen(conn))
        later = plan.get('next_session')
        if later:
            review['next'] = f"Sesi berikutnya: {later['task']} · {later['title']} ({later['minutes']} menit). {later['reason']}"
        elif plan['task'] and plan.get('direction'):
            review['next'] = f"{plan['task']} — {plan['direction']}"
        else:
            review['next'] = plan['reason']
        review['next_task'] = plan['task']
        return json.dumps(review)

    def change(self, action, payload):
        ident, revision = payload.get('id'), payload.get('rev')
        if not isinstance(ident, str) or len(ident) > 40 or type(revision) is not int or revision < 0:
            raise Problem('ID atau revisi percobaan tidak valid.')
        if action == 'retry':
            self._evaluate(ident, revision)
            return
        with self.db(write=True) as conn:
            row = conn.execute('SELECT * FROM attempts WHERE id=?', (ident,)).fetchone()
            if not row:
                raise Problem('Percobaan tidak ditemukan. Muat ulang halaman.', 404)
            state = row['state']
            if action == 'confirm' and state == 'confirmed' and revision == row['rev'] - 1:
                return  # retry of exactly the accepted transition
            if row['rev'] != revision or state not in {'draft', 'reviewed'}:
                raise Problem('Versi sudah berubah atau catatan sudah dikunci. Muat ulang sebelum mencoba lagi.', 409)
            task = self.tasks[row['task_id']]
            job = conn.execute('SELECT 1 FROM evaluation_queue WHERE attempt_id=?', (ident,)).fetchone()
            if job and action != 'skip':
                raise Problem('Jawaban sudah tersimpan; evaluasi masih tertunda.', 409)
            if action == 'skip':
                # An unavailable evaluation cannot force the learner to discard the submitted answer.
                conn.execute('DELETE FROM evaluation_queue WHERE attempt_id=?', (ident,))
                conn.execute('DELETE FROM draft_receipts WHERE attempt_id=?', (ident,))
                if job:
                    conn.execute("UPDATE attempts SET state='skipped', rev=rev+1 WHERE id=?", (ident,))
                else:
                    conn.execute("UPDATE attempts SET state='skipped', answer='', seconds=NULL, review=NULL, rev=rev+1 WHERE id=?", (ident,))
            elif action in {'draft', 'submit'} and state == 'draft':
                today = self.clock()
                if action == 'submit' and not availability(today, task):
                    raise Problem('Pengiriman tugas ini ditutup pada fase penutupan atau tanggal ujian.', 409)
                answer = text(payload.get('answer'), 6000, 'Jawaban')
                elapsed = seconds(payload.get('seconds'), draft=action == 'draft')
                if task.reading:
                    try:
                        answer = task.reading.validate(answer, draft=action == 'draft')
                    except ValueError as exc:
                        raise Problem(str(exc)) from exc
                if action == 'submit' and not answer.strip():
                    raise Problem('Isi jawaban sebelum mengirim.')
                study_date = row['study_date']
                if action == 'submit':
                    declared = payload.get('independent', False)
                    if type(declared) is not bool:
                        raise Problem('Status latihan mandiri tidak valid.')
                    previous = conn.execute("SELECT 1 FROM attempts WHERE task_id=? AND id<>? LIMIT 1",
                                            (row['task_id'], ident)).fetchone()
                    independence = {'declared': declared, 'fresh': previous is None}
                    study_date = today.isoformat()
                    conn.execute('INSERT INTO evaluation_queue(attempt_id, independence, scope) VALUES (?,?,?)',
                                 (ident, json.dumps(independence), self._evaluation_scope))
                tag = payload.get('receipt', '') if action == 'draft' else ''
                if not isinstance(tag, str) or (tag and (len(tag) != 36 or any(c not in '0123456789abcdef-' for c in tag))):
                    raise Problem('Tanda penyimpanan draf tidak valid.')
                if tag:
                    conn.execute('INSERT INTO draft_receipts VALUES (?,?) ON CONFLICT(attempt_id) DO UPDATE SET tag=excluded.tag', (ident, tag))
                else:
                    conn.execute('DELETE FROM draft_receipts WHERE attempt_id=?', (ident,))
                updated = conn.execute('UPDATE attempts SET answer=?, seconds=?, state=?, review=?, study_date=?, rev=rev+1 WHERE id=? RETURNING *',
                                       (answer, elapsed, 'reviewed' if action == 'submit' else 'draft', None, study_date, ident)).fetchone()
                if action == 'draft':
                    return {**self._view(updated), 'draft_receipt': tag}  # exact acknowledged revision, not a later read
            elif action == 'edit' and state == 'reviewed':
                elapsed = seconds(payload.get('seconds'))
                previous = json.loads(row['review'])
                # Legacy v0 never stored a versioned checker result. Do not assign one retroactively.
                assessment = previous.get('assessment') or {**previous['feedback'], 'criterion_id': None,
                                                             'checker_version': None, 'method': 'legacy_unversioned'}
                review = _review(task, row['answer'], payload.get('repair'), payload.get('quote'), payload.get('note'),
                                 assessment, previous.get('independence'), payload.get('criterion', ''))
                proposal = self._preview(conn, row, self.clock(), elapsed, review)
                conn.execute('UPDATE attempts SET seconds=?, review=?, rev=rev+1 WHERE id=?', (elapsed, proposal, ident))
            elif action == 'confirm' and state == 'reviewed':
                conn.execute("UPDATE attempts SET state='confirmed', confirmed_at=?, rev=rev+1 WHERE id=?",
                             (datetime.now(timezone.utc).isoformat(timespec='seconds'), ident))
            else:
                raise Problem('Tindakan tidak tersedia pada tahap ini.', 409)

        # Both original answer and pending job are committed before running a checker.
        if action == 'submit':
            self._evaluate(ident, revision + 1)

    def _evaluate(self, ident, revision):
        if not self._evaluation_lock.acquire(blocking=False):
            return
        try:
            with self.db() as conn:
                row = conn.execute('SELECT * FROM attempts WHERE id=?', (ident,)).fetchone()
                job = conn.execute('SELECT * FROM evaluation_queue WHERE attempt_id=?', (ident,)).fetchone()
                hold = conn.execute('SELECT 1 FROM evaluation_gate WHERE id=1').fetchone()
            if not row or not job or row['rev'] != revision:
                raise Problem('Tidak ada evaluasi tertunda untuk versi ini. Muat ulang halaman.', 409)
            if (job['scope'] == 'guarded' and hold) or job['scope'] != self._evaluation_scope:
                return  # explicitly pending, never transfer a job to another evaluator class
            task = self.tasks[row['task_id']]
            if not availability(self.clock(), task):
                raise Problem('Evaluasi baru ditutup pada fase ini. Jawaban tetap tersimpan.', 409)
            try:
                result = self.evaluator(row['task_id'], row['answer'])
                if result.get('status') == UNAVAILABLE:
                    self._evaluation_failure(ident, revision, 'unavailable')
                    return
                review = _review(task, row['answer'], '', '', '', result, json.loads(job['independence']))
            except QuotaStop as exc:
                if job['scope'] == 'guarded':
                    self._evaluation_failure(ident, revision, exc.reason, hold=True)
                else:
                    self._evaluation_failure(ident, revision, 'failure')
                return
            except Exception as exc:
                self._evaluation_failure(ident, revision, 'timeout' if isinstance(exc, TimeoutError) else 'failure')
                return
            with self.db(write=True) as conn:
                today = self.clock()
                if not availability(today, task):
                    raise Problem('Evaluasi baru ditutup pada fase ini. Jawaban tetap tersimpan.', 409)
                current = conn.execute('SELECT rev FROM attempts WHERE id=?', (ident,)).fetchone()
                if not current or current['rev'] != revision:
                    return  # another tab skipped or completed it; do not resurrect
                proposal = self._preview(conn, row, today, row['seconds'], review)
                conn.execute('UPDATE attempts SET review=?, rev=rev+1 WHERE id=?', (proposal, ident))
                conn.execute('DELETE FROM evaluation_queue WHERE attempt_id=?', (ident,))
        finally:
            self._evaluation_lock.release()

    def _evaluation_failure(self, ident, revision, reason, *, hold=False):
        with self.db(write=True) as conn:
            if hold:
                conn.execute('INSERT INTO evaluation_gate (id, reason) VALUES (1, ?) ON CONFLICT(id) DO NOTHING', (reason,))
            conn.execute('UPDATE evaluation_queue SET reason=? WHERE attempt_id=? AND EXISTS (SELECT 1 FROM attempts WHERE id=? AND rev=?)',
                         (reason, ident, ident, revision))
        logging.getLogger(__name__).warning('event=evaluation_pending reason=%s', reason)


def _review(task, answer, repair, manual_quote, manual_note, assessment, independence=None, criterion=''):
    repair = text(repair, 6000, 'Perbaikan').strip()
    quote = text(manual_quote, 300, 'Kutipan manual').strip()
    note = text(manual_note, 500, 'Catatan manual').strip()
    criterion = text(criterion, 3, 'Kriteria Writing')
    if task.reading and (repair or quote or note):
        raise Problem('Periksa kembali kunci dan bukti Reading; jawaban dan kunci tidak bisa diedit setelah dikirim.')
    if bool(quote) != bool(note) or (quote and quote not in answer):
        raise Problem('Catatan manual perlu satu kutipan persis dari jawaban asli dan satu catatan.')
    if task.essay and quote and criterion not in {item['id'] for item in assessment['essay']['criteria']}:
        raise Problem('Pilih satu kriteria yang sesuai dengan catatan Writing.')
    feedback = assessment
    evidence = []
    independence = independence or {'declared': False, 'fresh': False}
    independent = task.stage == 'Transfer' and independence['declared'] and independence['fresh']
    if quote:
        feedback = dict(status='Manual review', source='Umpan balik manual', quote=quote, note=note,
                        fix='', method='manual', criterion_id=assessment['criterion_id'], checker_version=None)
        if task.essay:
            feedback.update(essay=assessment['essay'], manual_criterion=criterion)
    elif task.rule_id and feedback.get('method') in {'deterministic', 'legacy_unversioned'}:
        if feedback['fix'] and feedback['quote'] and feedback['quote'] in answer:
            outcome = 'Transfer miss' if independent else 'Observed'
            evidence.append({'rule_id': task.rule_id, 'outcome': outcome, 'quote': feedback['quote']})
            if repair == feedback['fix']:
                evidence.append({'rule_id': task.rule_id, 'outcome': 'Repair', 'quote': repair})
        elif independent and feedback['status'] == 'Correct' and feedback.get('checker_version') == 2:
            checks = feedback.get('checks', [])
            if len(checks) == 3 and all(c['quote'] and c['quote'] in answer for c in checks):
                evidence.append({'rule_id': task.rule_id, 'outcome': 'Transfer pass',
                                 'quote': '\n'.join(c['quote'] for c in checks)})
    return {'assessment': assessment, 'feedback': feedback, 'repair': repair, 'evidence': evidence, 'manual_quote': quote,
            'independence': independence,
            'manual_note': note, 'next': task.next_prompt, 'manual_criterion': criterion if task.essay and quote else '',
            'essay_revision': measurements(repair) if task.essay and repair else None,
            'repair_checked': any(item['outcome'] == 'Repair' for item in evidence) or
                              bool(task.bank.task_id in DRILLS and repair and not quote and repair.upper() == assessment['fix'])}


def _progress(today, records):
    by_skill = {skill: {'attempts': 0, 'seconds': 0} for skill in ('Writing', 'Speaking', 'Reading', 'Listening')}
    today_seconds = 0
    days = set()
    latest_reading = None
    errors = Counter()
    for row in records:
        counters = by_skill[row['skill']]
        counters['seconds'] += row['seconds']
        counters['attempts'] += 1
        days.add(row['study_date'])
        if row['study_date'] == today.isoformat():
            today_seconds += row['seconds']
        reading = row['review']['feedback'].get('reading')
        if reading:
            if latest_reading is None:
                latest_reading = {'task': row['task'], 'date': row['study_date'],
                                  'correct': reading['correct'], 'total': reading['total']}
            errors.update({item['kind'] for item in reading['items']
                           if item['outcome'] not in {'Correct', 'Unanswered'}})
    return {'skills': by_skill, 'today_seconds': today_seconds, 'study_days': len(days),
            'latest_reading': latest_reading, 'reading_errors': [{'kind': k, 'sets': n} for k, n in sorted(errors.items())]}
