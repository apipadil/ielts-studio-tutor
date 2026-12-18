"""One local recommendation per day, driven by confirmed practice only."""
from datetime import timedelta

from adaptive_engine.engine import phase_label

from .coach import SETTINGS, TASK, availability, recommend
from .drills import DRILLS
from .headings import HEADING_SETS
from .reading import SETS


WRITING_FOLLOWUPS = ('QW1-V1', 'QW1-A1', 'QW1-M', 'QW1-V2', 'QW1-A2')


def _pick(today, records, evidence, tasks, seen, minutes):
    phase = phase_label(today, SETTINGS)
    if phase == 'Exam day':
        return None
    budget = min(minutes, 10) if phase.endswith('Closing') else minutes
    available = {code for code, task in tasks.items()
                 if code not in seen and task.minutes <= budget and availability(today, task)}
    if not available:
        return None
    writing = [row for row in records if row['skill'] == 'Writing']
    reading = [row for row in records if row['skill'] == 'Reading']

    def by_focus(focus):
        return recommend(today, records, evidence, tasks, focus, seen)

    def suggestion(code, why):
        if code not in available:
            return None
        task = tasks[code]
        title = (task.reading.title if task.reading else task.essay.title if task.essay else
                 DRILLS[code].title if code in DRILLS else 'Subject–verb agreement')
        finish = ('Jawab soal, tinjau satu bukti dari bacaan, lalu konfirmasi.' if task.reading else
                  'Kirim satu draf, cek satu prioritas perbaikan, lalu konfirmasi.' if task.essay else
                  'Kirim jawaban, tinjau satu poin dari hasil, lalu konfirmasi.')
        return {'task': code, 'title': title, 'prompt': task.prompt, 'skill': task.bank.skill,
                'minutes': task.minutes, 'reason': why, 'finish': finish}

    def reading_task():
        plan = by_focus('Reading')
        if task := suggestion(plan['task'], plan['reason']):
            return task
        for code in (*SETS, *HEADING_SETS):
            if task := suggestion(code, 'Bacaan baru yang muat dalam waktu sesi. Tinjau satu jawaban dengan bukti dari teks.'):
                return task
        return None

    if not writing and (task := suggestion(TASK, 'Mulai dari cek Writing singkat: belum ada latihan Writing terkonfirmasi di database ini.')):
        return task
    # Rotate skills, but revisit a confirmed headings miss using a fresh form.
    if not reading or (records and records[0]['skill'] == 'Writing'):
        if task := reading_task():
            return task
    # Longer writing is offered only when the learner picked a fitting time box.
    if today >= SETTINGS.phase2_start:
        for code in ('WT-02', 'WT-01'):
            if task := suggestion(code, 'Waktu sesi cukup untuk satu latihan Academic Writing. Pemeriksaan lokal menilai hal yang bisa dicek, bukan band.'):
                return task
    plan = by_focus('Writing')
    if task := suggestion(plan['task'], plan['reason']):
        return task
    for code in (*WRITING_FOLLOWUPS, *DRILLS):
        if task := suggestion(code, 'Prompt Writing baru untuk cek atau tinjauan singkat, bukan bukti penguasaan.'):
            return task
    return reading_task()


def daily_plan(today, records, evidence, tasks, seen_task_ids, minutes):
    """Never invent a score, replay an exposed prompt or stack missed days."""
    phase = phase_label(today, SETTINGS)
    seen = set(seen_task_ids) | {r['task'] for r in records}
    date = today.isoformat()
    records = [r for r in records if r['study_date'] <= date]
    session = {'mode': 'guided', 'date': date, 'phase': phase, 'task': None, 'minutes_available': minutes}
    if phase == 'Exam day':
        return session | {'status': 'closed', 'reason': 'Tidak ada latihan baru pada atau setelah hari ujian. Riwayat tetap tersedia.'}
    if any(r['study_date'] == date for r in records):
        tomorrow = today + timedelta(days=1)
        next_task = _pick(tomorrow, records, evidence, tasks, seen, minutes)
        next_session = {'date': tomorrow.isoformat(), **next_task} if next_task else None
        return session | {'status': 'complete', 'reason': 'Satu sesi terkonfirmasi. Latihan hari ini selesai.', 'next_session': next_session}
    task = _pick(today, records, evidence, tasks, seen, minutes)
    if not task:
        return session | {'status': 'exhausted', 'reason': 'Tidak ada prompt baru yang cocok. Tinjau satu hasil lama atau ubah durasi; ini bukan tanda sudah menguasai materi.'}
    return session | task | {'status': 'ready'}
