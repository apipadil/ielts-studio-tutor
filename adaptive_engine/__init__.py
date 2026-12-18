"""Isolated, deterministic re-implementation of the IELTS Studio Coach logic.

This package is a project-local engine only. It does not import studio_ops,
does not hold credentials, and never opens a network connection or the live
Google Sheets workbook. All inputs are plain Python data structures that the
caller must supply (typically a de-identified snapshot of the sheet schema).

It exists purely to let the adaptive-selector and rule-transfer rules that
are encoded as spreadsheet formulas in the production workbook be exercised
by pytest, deterministically and offline.
"""
