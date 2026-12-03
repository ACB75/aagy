#!/usr/bin/env python3
"""Pruebas de la puerta release-gate (security_governance.py, VERIFICATION_MATRIX.md)."""

from __future__ import annotations

import hashlib
from pathlib import Path
import sys

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

import security_governance as sg  # noqa: E402

HEAD = "a" * 40
CONTROLS_HEADER = ("| id | control | obligatorio | estado | prueba_positiva | prueba_negativa | Justificación |\n"
                   "| --- | --- | --- | --- | --- | --- | --- |\n")


def _matrix(commit: str = HEAD[:7], policy: str = "none", rows: str = "") -> str:
    return ("# Matriz\n\n| git_commit | artifact | policy_sha256 |\n| --- | --- | --- |\n"
            f"| {commit} | pkg.zip | {policy} |\n\n" + CONTROLS_HEADER + rows)


OK_ROW = "| VC-01 | gate | sí | Cumple | test_a | test_b | |\n"


def test_all_mandatory_ok_approves() -> None:
    result = sg.evaluate_matrix(_matrix(rows=OK_ROW + "| VC-02 | x | no | No aplicable | | | sin backups |\n"),
                                HEAD, "none")
    assert result.decision == sg.DECISION_APPROVE and not result.stale


def test_mandatory_fail_or_pending_blocks_without_averaging() -> None:
    rows = OK_ROW * 5 + "| VC-09 | z | sí | Incumple | | | |\n"
    assert sg.evaluate_matrix(_matrix(rows=rows), HEAD, "none").decision == sg.DECISION_BLOCK
    rows = OK_ROW + "| VC-09 | z | sí | Pendiente | | | |\n"
    assert sg.evaluate_matrix(_matrix(rows=rows), HEAD, "none").decision == sg.DECISION_BLOCK


def test_optional_open_controls_approve_with_conditions() -> None:
    rows = OK_ROW + "| VC-05 | alertado | no | Pendiente | | | |\n"
    assert sg.evaluate_matrix(_matrix(rows=rows), HEAD, "none").decision == sg.DECISION_CONDITIONS


def test_stale_commit_or_policy_turns_everything_pending() -> None:
    result = sg.evaluate_matrix(_matrix(commit="bbbbbbb", rows=OK_ROW), HEAD, "none")
    assert result.decision == sg.DECISION_BLOCK and result.controls[0].state == sg.STATE_PENDING
    result = sg.evaluate_matrix(_matrix(policy="deadbeef", rows=OK_ROW), HEAD, "abc")
    assert result.decision == sg.DECISION_BLOCK and "policy_sha256" in result.stale[0]


def test_mandatory_ok_needs_positive_and_negative_tests() -> None:
    result = sg.evaluate_matrix(_matrix(rows="| VC-01 | gate | sí | Cumple | test_a | | |\n"), HEAD, "none")
    assert result.decision == sg.DECISION_BLOCK and "prueba" in result.controls[0].reason


def test_not_applicable_needs_justification_and_unknown_state_is_pending() -> None:
    rows = OK_ROW + "| VC-02 | x | sí | No aplicable | | | |\n| VC-03 | y | no | Quizá | | | |\n"
    result = sg.evaluate_matrix(_matrix(rows=rows), HEAD, "none")
    assert [c.state for c in result.controls] == [sg.STATE_OK, sg.STATE_PENDING, sg.STATE_PENDING]
    assert result.decision == sg.DECISION_BLOCK


def test_missing_tables_or_no_mandatory_controls_block() -> None:
    assert sg.evaluate_matrix("# vacío\n", HEAD, "none").decision == sg.DECISION_BLOCK
    rows = "| VC-05 | x | no | Cumple | a | b | |\n"
    assert sg.evaluate_matrix(_matrix(rows=rows), HEAD, "none").decision == sg.DECISION_BLOCK


def test_release_gate_reads_policy_hash_and_matrix(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    (root / ".git").mkdir(parents=True)
    assert sg.release_gate(root, {}, head_of=lambda _r: HEAD).decision == sg.DECISION_BLOCK  # sin matriz
    (root / ".governance").mkdir()
    policy = b'{"schema_version": 1}'
    (root / ".governance" / "aecb-security.json").write_bytes(policy)
    matrix = root / "doc" / "00-governance" / "security" / "VERIFICATION_MATRIX.md"
    matrix.parent.mkdir(parents=True)
    matrix.write_text(_matrix(policy=hashlib.sha256(policy).hexdigest(), rows=OK_ROW), encoding="utf-8")
    assert sg.release_gate(root, {}, head_of=lambda _r: HEAD).decision == sg.DECISION_APPROVE


def test_plugin_template_blocks_until_filled() -> None:
    template = _SCRIPTS_DIR.parent.parent / "doc" / "00-governance" / "templates" / "security" / "VERIFICATION_MATRIX.md"
    result = sg.evaluate_matrix(template.read_text(encoding="utf-8"), HEAD, "none")
    assert result.decision == sg.DECISION_BLOCK and len(result.controls) == 5
