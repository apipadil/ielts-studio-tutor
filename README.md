# IELTS Studio Tutor

**Offline-first, zero-dependency adaptive learning and assessment web studio built with Python 3.11+, SQLite, and vanilla JavaScript.**

Designed to demonstrate structured instructional design, adaptive competency sequencing, verifiable rule-based feedback, and privacy-first local persistence without external runtime packages or cloud dependencies.

---

## Core Architecture & Features

| Module | Path | Responsibility |
| :--- | :--- | :--- |
| **Adaptive Engine** | `adaptive_engine/engine.py` | Selects the next highest-priority study drill based on confirmed learner history, active phase, and daily time budget—preventing missed-day backlog pileups. |
| **Local Web Studio** | `web_studio/__main__.py`, `static/studio.js` | Loopback-only HTTP server with CSRF origin/token protection (`X-Studio-Token`), dual-pane Reading UI, and debounced autosave. |
| **SQLite Persistence** | `web_studio/store.py`, `schema.py` | Local-only SQLite storage with strict schema verification and non-destructive submission archiving (original learner answers are preserved prior to evaluation). |
| **Reading & Matching Headings** | `web_studio/reading.py`, `headings.py` | Split-pane passage/question interface, flag-for-review controls, and exact-quote evidence highlighting on submission. |
| **Rule-Based Writing Checks** | `web_studio/assessment.py`, `writing.py`, `evaluation.py` | Deterministic subject–verb agreement diagnostics, word-count/structure guidance, and Task 1 numeric-claim verification without external LLM calls. |
| **Coach & Checkpoint Flow** | `web_studio/coach.py`, `tutor.py`, `checkpoint.py`, `drills.py` | Daily coaching loop, focus overrides, and structured local confirmation checkpoints. |

---

## Design Principles

- **Zero External Dependencies:** Runs strictly on the Python 3.11+ standard library (`http.server`, `sqlite3`, `re`, `json`) plus lightweight HTML/CSS/JS.
- **Privacy-First & Offline-Capable:** All learner drafts, responses, and checkpoints stay on loopback (`127.0.0.1`) in a local SQLite database.
- **Verifiable Feedback Over Black-Box Scoring:** Separates deterministic, auditable diagnostics (exact passage quotes, rule-based grammar/claim checks) from unverified band estimates.

---

## Quick Start

```bash
# Python 3.11+ required (no pip install needed)
python3 -m web_studio
```

On Windows, double-click `run.bat` (see `START_TUTOR.md` for full Indonesian learner guide and `WINDOWS_SMOKE_TEST.md` for verification checklist).

## Running Verification Tests

```bash
python3 -m unittest discover -s tests -v
```
