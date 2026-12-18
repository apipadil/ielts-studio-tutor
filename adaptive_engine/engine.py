"""Deterministic re-implementation of the Coach / Errors / Evidence formulas.

Every function here is a pure function of its explicit inputs (no file I/O,
no network, no clock reads other than the ``today`` argument the caller
passes in). The field names and branch order are transcribed from the
production spreadsheet formulas (Coach!B36:B45, Errors!J:U, Evidence!E:K)
read from a local, owner-authorised snapshot during development; this
module holds no learner data and no connection to the workbook.

Serial dates use the Sheets epoch (1899-12-30) so fixtures can be written
either as ``date`` objects (via ``serial()``) or as raw ints, exactly like
the sheet.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Optional

EPOCH = date(1899, 12, 30)

VALID_OUTCOMES = {"Observed", "Repair", "Transfer pass", "Transfer miss"}
SETBACK_OUTCOMES = {"Observed", "Transfer miss"}


def serial(d: date) -> int:
    """Convert a calendar date to the sheet's serial day number."""
    return (d - EPOCH).days


def from_serial(n: int) -> date:
    return EPOCH + timedelta(days=n)


# --------------------------------------------------------------------------
# Settings (Settings!B5:B28 analogue)
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Settings:
    exam_date: int  # Settings!B6
    overall_target: float = 6.5  # Settings!B7
    review_cadence_days: int = 3  # Settings!B10 (first-seen + cadence)
    evidence_required_transfers: int = 3  # Settings!B25
    review_after_new_error_days: int = 1  # Settings!B26
    review_after_first_pass_days: int = 3  # Settings!B27
    review_after_later_pass_days: int = 7  # Settings!B28
    phase2_start: date = date(2026, 12, 10)
    phase3_start: date = date(2026, 12, 24)
    phase4_start: date = date(2027, 1, 7)  # heavy/simulation cutoff + 1


# --------------------------------------------------------------------------
# Row models (Practice A:F, Errors A:F + M + N, Evidence A:D, Bank A:D)
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class PracticeRow:
    date_serial: int        # Practice!A
    skill: str               # Practice!B  (Writing/Speaking/Reading/Listening)
    stage: str                # Practice!C  (Diagnostic/Transfer/Repair/...)
    attempt_id: str           # Practice!D
    minutes: int              # Practice!E
    prompt_id: str            # Practice!F  (Bank task ID actually attempted)


@dataclass(frozen=True)
class ErrorRow:
    rule_id: str                       # Errors!M
    skill: str                          # Errors!B
    description: str = ""               # Errors!C
    first_seen_serial: Optional[int] = None  # Errors!A
    override_instruction: str = ""      # Errors!F
    due_override_serial: Optional[int] = None  # Errors!N


@dataclass(frozen=True)
class EvidenceRow:
    attempt_id: str   # Evidence!A
    rule_id: str       # Evidence!B
    outcome: str        # Evidence!C
    supporting_text: str = ""  # Evidence!D


@dataclass(frozen=True)
class BankRow:
    task_id: str
    skill: str
    category: str   # e.g. "Quick 15", "Task 2", "Part 2", ...


# --------------------------------------------------------------------------
# Evidence view (Evidence!E:K analogue) — joins Evidence rows to Practice/
# Errors and computes the Data check column exactly as the sheet does.
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class EvidenceDerived:
    source: EvidenceRow
    attempt_date_serial: Optional[int]
    attempt_skill: Optional[str]
    attempt_stage: Optional[str]
    attempt_prompt_id: Optional[str]
    data_check: str
    rule_skill: Optional[str]
    status_label: str

    @property
    def ok(self) -> bool:
        return self.data_check == "OK"


def _practice_index(practice_rows):
    by_attempt = {}
    for row in practice_rows:
        by_attempt.setdefault(row.attempt_id, []).append(row)
    return by_attempt


def build_evidence_view(practice_rows, error_rows, evidence_rows, today: int):
    """Mirror Evidence!E5:K504. Returns a list[EvidenceDerived]."""
    practice_by_attempt = _practice_index(practice_rows)
    rule_counts = {}
    rule_skill_by_id = {}
    for e in error_rows:
        rule_counts[e.rule_id] = rule_counts.get(e.rule_id, 0) + 1
        rule_skill_by_id.setdefault(e.rule_id, e.skill)

    out = []
    for ev in evidence_rows:
        matches = practice_by_attempt.get(ev.attempt_id, [])
        unique_attempt = len(matches) == 1
        practice = matches[0] if unique_attempt else None
        attempt_date = practice.date_serial if practice else None
        attempt_skill = practice.skill if practice else None
        attempt_stage = practice.stage if practice else None
        attempt_prompt_id = practice.prompt_id if practice else None

        rule_skill = rule_skill_by_id.get(ev.rule_id) if rule_counts.get(ev.rule_id, 0) == 1 else None

        # IFS branch order, exactly as Evidence!I.
        if (
            not ev.attempt_id
            or not ev.rule_id
            or not ev.outcome
            or len(ev.supporting_text.strip()) == 0
        ):
            data_check = "Missing input/evidence"
        elif not unique_attempt:
            data_check = "Attempt missing or duplicate"
        elif rule_counts.get(ev.rule_id, 0) != 1:
            data_check = "Rule missing or duplicate"
        elif not isinstance(attempt_date, int) or attempt_date <= 0 or attempt_date > today:
            data_check = "Missing/invalid attempt date"
        elif not rule_skill or attempt_skill != rule_skill:
            data_check = "Skill mismatch"
        elif ev.outcome not in VALID_OUTCOMES:
            data_check = "Invalid outcome"
        elif ev.outcome in ("Transfer pass", "Transfer miss") and (
            attempt_stage != "Transfer" or not attempt_prompt_id
        ):
            data_check = "Transfer needs a fresh task ID and Transfer stage"
        else:
            data_check = "OK"

        if data_check != "OK":
            status_label = "Excluded until corrected"
        elif ev.outcome == "Repair":
            status_label = "Repair logged; not a transfer pass"
        elif ev.outcome == "Transfer pass":
            status_label = "Counts once per distinct attempt after the last setback"
        else:
            status_label = "Evidence linked"

        out.append(
            EvidenceDerived(
                source=ev,
                attempt_date_serial=attempt_date,
                attempt_skill=attempt_skill,
                attempt_stage=attempt_stage,
                attempt_prompt_id=attempt_prompt_id,
                data_check=data_check,
                rule_skill=rule_skill,
                status_label=status_label,
            )
        )
    return out


# --------------------------------------------------------------------------
# Error derived state (Errors!N:U analogue)
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class ErrorDerived:
    rule: ErrorRow
    status: str                  # Errors!R  Check rule / Log evidence / Open / Testing / Cleared
    reset_point: Optional[int]   # Errors!O
    pass_count: int              # Errors!P  (distinct attempts, Transfer pass, after reset)
    distinct_pass_dates: int
    distinct_pass_prompts: int
    due_serial: Optional[int]    # Errors!Q
    setback_count: int           # Errors!S  (all-time, this rule)
    priority: Optional[int]      # Errors!T
    instruction: str             # Errors!U


def _valid_rule(rule: ErrorRow, error_rows) -> bool:
    same_id = sum(1 for e in error_rows if e.rule_id == rule.rule_id)
    return bool(rule.rule_id) and same_id == 1 and bool(rule.skill) and bool(rule.description)


def compute_error_derived(error_rows, evidence_view, today: int, settings: Settings):
    """Mirror Errors!N5:U204 for every row. Returns list[ErrorDerived]."""
    out = []
    for rule in error_rows:
        if not _valid_rule(rule, error_rows):
            out.append(
                ErrorDerived(
                    rule=rule, status="Check rule", reset_point=None, pass_count=0,
                    distinct_pass_dates=0, distinct_pass_prompts=0, due_serial=None,
                    setback_count=0, priority=None, instruction="",
                )
            )
            continue

        ok_for_rule = [ev for ev in evidence_view if ev.source.rule_id == rule.rule_id and ev.ok]
        if not ok_for_rule:
            instruction = _instruction(rule)
            out.append(
                ErrorDerived(
                    rule=rule, status="Log evidence", reset_point=None, pass_count=0,
                    distinct_pass_dates=0, distinct_pass_prompts=0, due_serial=None,
                    setback_count=0, priority=None, instruction=instruction,
                )
            )
            continue

        setback_dates = [
            ev.attempt_date_serial for ev in ok_for_rule if ev.source.outcome in SETBACK_OUTCOMES
        ]
        first_seen_component = (rule.first_seen_serial - 1) if isinstance(rule.first_seen_serial, int) else 0
        reset_point = max([first_seen_component] + setback_dates) if setback_dates else first_seen_component

        pass_rows = [
            ev for ev in ok_for_rule
            if ev.source.outcome == "Transfer pass" and ev.attempt_date_serial is not None
            and ev.attempt_date_serial > reset_point
        ]
        pass_count = len({ev.source.attempt_id for ev in pass_rows})
        distinct_dates = len({ev.attempt_date_serial for ev in pass_rows})
        distinct_prompts = len({ev.attempt_prompt_id for ev in pass_rows})

        # Setback count S is all-time for this rule (no reset-point filter), per Errors!S.
        setback_attempt_ids = {
            ev.source.attempt_id for ev in ok_for_rule if ev.source.outcome in SETBACK_OUTCOMES
        }
        setback_count = len(setback_attempt_ids)

        if (
            pass_count >= settings.evidence_required_transfers
            and distinct_dates >= 2
            and distinct_prompts >= 2
        ):
            status = "Cleared"
        elif pass_count > 0:
            status = "Testing"
        else:
            status = "Open"

        if status in ("Cleared", "Check rule", "Log evidence"):
            due_serial = None
        elif isinstance(rule.due_override_serial, int):
            due_serial = rule.due_override_serial
        elif pass_count == 0:
            due_serial = reset_point + settings.review_after_new_error_days
        else:
            last_pass_date = max((ev.attempt_date_serial for ev in pass_rows), default=reset_point)
            cadence = (
                settings.review_after_first_pass_days
                if pass_count == 1
                else settings.review_after_later_pass_days
            )
            due_serial = last_pass_date + cadence

        if isinstance(due_serial, int) and due_serial <= today:
            priority = (
                100
                + min(14, today - due_serial)
                + min(10, setback_count) * 3
                + (2 if rule.skill in ("Writing", "Speaking") else 0)
            )
        else:
            priority = None

        instruction = _instruction(rule)

        out.append(
            ErrorDerived(
                rule=rule, status=status, reset_point=reset_point, pass_count=pass_count,
                distinct_pass_dates=distinct_dates, distinct_pass_prompts=distinct_prompts,
                due_serial=due_serial, setback_count=setback_count, priority=priority,
                instruction=instruction,
            )
        )
    return out


_SKILL_TEMPLATE = {
    "Writing": "Write a fresh paragraph addressing the same criterion; underline the corrected structure.",
    "Speaking": "Answer a fresh cue without a script; record and review the same feature.",
    "Reading": "Use a fresh question of the same type; point to the exact text evidence.",
    "Listening": "Use an unseen item of the same type; explain the distractor after checking the key.",
}


def _instruction(rule: ErrorRow) -> str:
    if not rule.rule_id:
        return ""
    if rule.override_instruction:
        return rule.override_instruction
    return _SKILL_TEMPLATE.get(rule.skill, "Use a new task and document the evidence.")


# --------------------------------------------------------------------------
# Coach route selection (Coach!B36:B45 analogue)
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class CoachResult:
    route: str                      # DUE / QUICK_REVIEW / FIX / LINK / REVIEW_EMPTY / POOL_EMPTY
                                      # / PLAN / MOCK / TASK
    focus: Optional[str] = None
    task_id: Optional[str] = None
    due_rule_id: Optional[str] = None
    due_count: int = 0
    reason: Optional[str] = None     # top due rule's rule_id, when route is DUE/QUICK_REVIEW


def phase_label(today: date, settings: Settings) -> str:
    exam_date = from_serial(settings.exam_date)
    if today < settings.phase2_start:
        return "Phase 1/4 - Foundation"
    if today < settings.phase3_start:
        return "Phase 2/4 - Application"
    if today < settings.phase4_start:
        return "Phase 3/4 - Simulation"       # heavy practice allowed through Jan 6
    if today < exam_date:
        return "Phase 4/4 - Closing"          # light-only window (Jan 7-9)
    return "Exam day"                          # Jan 10+: no new practice/scores


def _due_list(error_derived):
    due = [e for e in error_derived if e.priority is not None]
    # Sort by priority desc, then due date asc — mirrors Coach!15 SORT(...,8,FALSE,4,TRUE).
    due.sort(key=lambda e: (-e.priority, e.due_serial))
    return due


def select_task_id(mode: str, focus: str, practice_rows, error_derived, bank_rows):
    writing_diag_done = any(
        p.skill == "Writing" and p.stage == "Diagnostic" and p.date_serial > 0 and p.attempt_id
        for p in practice_rows
    )
    speaking_diag_done = any(
        p.skill == "Speaking" and p.stage == "Diagnostic" and p.date_serial > 0 and p.attempt_id
        for p in practice_rows
    )
    if mode == "Otomatis" and not writing_diag_done:
        return "W01"
    if mode == "Otomatis" and not speaking_diag_done:
        return "S01"

    attempted_ids = {p.prompt_id for p in practice_rows if p.prompt_id}
    want_skill = "Reading" if focus in ("Mixed", "", None) else focus
    for b in bank_rows:
        if b.skill != want_skill:
            continue
        if mode == "15 menit":
            if b.category != "Quick 15":
                continue
        else:
            if b.category == "Quick 15" or b.task_id in ("W01", "S01"):
                continue
        if b.task_id in attempted_ids:
            continue
        return b.task_id
    return ""


def coach_route(
    mode: str,
    manual_focus: str,
    practice_rows,
    error_derived,
    bank_rows,
    *,
    has_mock_history: bool = False,
    weakest_section: Optional[str] = None,
) -> CoachResult:
    """Mirror Coach!B36 (focus), B39 (route) and B40 (task id)."""
    writing_diag_done = any(
        p.skill == "Writing" and p.stage == "Diagnostic" and p.date_serial > 0 and p.attempt_id
        for p in practice_rows
    )
    speaking_diag_done = any(
        p.skill == "Speaking" and p.stage == "Diagnostic" and p.date_serial > 0 and p.attempt_id
        for p in practice_rows
    )

    if manual_focus != "Otomatis":
        focus = manual_focus
    elif not writing_diag_done:
        focus = "Writing"
    elif not speaking_diag_done:
        focus = "Speaking"
    elif weakest_section:
        focus = weakest_section
    else:
        focus = "Reading"

    due = _due_list(error_derived)
    due_count = len(due)
    link_count = sum(1 for e in error_derived if e.status in ("Log evidence", "Check rule"))

    task_id = select_task_id(mode, focus, practice_rows, error_derived, bank_rows)

    if mode == "Mock penuh":
        return CoachResult(route="MOCK", focus=focus)
    if mode == "Review saja":
        if due_count > 0:
            return CoachResult(route="DUE", focus=focus, due_rule_id=due[0].rule.rule_id,
                                due_count=due_count, reason=due[0].rule.rule_id)
        return CoachResult(route="REVIEW_EMPTY", focus=focus)
    if mode == "15 menit":
        if manual_focus == "Otomatis" and due_count > 0:
            return CoachResult(route="QUICK_REVIEW", focus=focus, due_rule_id=due[0].rule.rule_id,
                                due_count=due_count, reason=due[0].rule.rule_id)
        if not task_id:
            return CoachResult(route="POOL_EMPTY", focus=focus)
        return CoachResult(route="TASK", focus=focus, task_id=task_id)
    if mode == "Fokus skill":
        if not task_id:
            return CoachResult(route="POOL_EMPTY", focus=focus)
        return CoachResult(route="TASK", focus=focus, task_id=task_id)

    # mode == "Otomatis"
    if due_count > 0:
        return CoachResult(route="DUE", focus=focus, due_rule_id=due[0].rule.rule_id,
                            due_count=due_count, reason=due[0].rule.rule_id)
    if not writing_diag_done:
        return CoachResult(route="TASK", focus=focus, task_id="W01")
    if not speaking_diag_done:
        return CoachResult(route="TASK", focus=focus, task_id="S01")
    if link_count > 0:
        return CoachResult(route="LINK", focus=focus)
    if not has_mock_history:
        return CoachResult(route="PLAN", focus=focus)
    if task_id:
        return CoachResult(route="TASK", focus=focus, task_id=task_id)
    return CoachResult(route="PLAN", focus=focus)


def invalid_evidence_count(evidence_view) -> int:
    """Mirror Coach!C8 — flagged (non-OK) evidence rows."""
    return sum(1 for ev in evidence_view if ev.data_check != "OK")
