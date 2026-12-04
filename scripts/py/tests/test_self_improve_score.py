#!/usr/bin/env python3
"""Pruebas de self_improve_score.py: balance coste/rendimiento y portabilidad de candidatos (#174)."""

from __future__ import annotations

import io
import json
from pathlib import Path
import sys
from unittest.mock import patch

import pytest

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

import self_improve  # noqa: E402
import self_improve_score as score  # noqa: E402


def _cand(cid: str = "c", trigger: str = "Pre-PR checks", learning: str = "Run pytest before PR.",
          occurrences: int = 3, confidence: float = 0.8, tier: str = "skill") -> self_improve.PromotionCandidate:
    return self_improve.PromotionCandidate(candidate_id=cid, trigger=trigger, learning=learning, domain="workflow",
                                           scope="project", occurrences=occurrences, confidence=confidence,
                                           recommended_tier=tier)


def test_cost_depends_on_what_loads_every_session() -> None:
    long_text = "x" * 4000
    rule = score.evaluate(_cand(learning=long_text, tier="rule"))
    skill = score.evaluate(_cand(learning=long_text, tier="skill"))
    script = score.evaluate(_cand(learning=long_text, tier="script"))
    assert rule.cost_tokens > skill.cost_tokens > script.cost_tokens > 0


def test_benefit_grows_with_occurrences_and_confidence() -> None:
    few = score.evaluate(_cand(occurrences=2, confidence=0.5))
    many = score.evaluate(_cand(occurrences=10, confidence=0.9))
    assert many.benefit_tokens > few.benefit_tokens and many.ratio > few.ratio


def test_verdict_thresholds() -> None:
    assert score.evaluate(_cand(occurrences=20, tier="script")).verdict == score.VERDICT_PROMOTE
    assert score.evaluate(_cand(occurrences=1, confidence=0.1, learning="y" * 6000, tier="rule")).verdict == \
        score.VERDICT_SKIP


def test_explicit_tier_overrides_recommended() -> None:
    cand = _cand(learning="z" * 2000, tier="skill")
    assert score.evaluate(cand, "rule").cost_tokens > score.evaluate(cand).cost_tokens


@pytest.mark.parametrize("text", [
    "Usa C:\\Users\\pepe\\repo para compilar",
    "edita /home/pepe/proyecto/app.py",
    "abre /Users/ana/code",
    "lee ~/notas.md",
    "conecta a nas.lan",
    "habla con acme-interno",
])
def test_leaks_detect_local_paths_and_consumer_terms(text: str) -> None:
    assert score.leaks(text, ("acme-interno",))


def test_portable_text_has_no_leaks() -> None:
    assert score.leaks("Run pytest -q scripts/py/tests before every PR.", ("acme-interno",)) == []


def test_rank_filters_leaks_and_sorts_by_ratio(tmp_path: Path) -> None:
    good = _cand("good", occurrences=8, tier="script")
    weak = _cand("weak", occurrences=2, tier="rule", learning="w" * 3000)
    leak = _cand("leak", learning="cd /home/pepe/x && make", occurrences=30)
    ranked = score.rank([weak, leak, good], terms=())
    assert [c.candidate_id for c, _ in ranked] == ["good", "weak"]


def test_discover_drops_non_portable_and_cli_reports_cost_perf(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    data = tmp_path / "data"
    for _ in range(3):
        self_improve.record_observation(repo_root=repo, pattern_id="portable", trigger="Pre-PR verification",
                                        learning="Always run pytest before PR.", domain="workflow", plugin_data_dir=data)
        self_improve.record_observation(repo_root=repo, pattern_id="local-path", trigger="Build",
                                        learning="Run make in C:\\Users\\pepe\\repo.", domain="workflow",
                                        plugin_data_dir=data)
    ids = [c.candidate_id for c in self_improve.discover_candidates(repo, plugin_data_dir=data)]
    assert ids == ["portable"]
    out = io.StringIO()
    with patch.object(sys, "stdout", out):
        assert self_improve.main(["--discover", "--repo-root", str(repo), "--plugin-data", str(data), "--json"]) == 0
    first = json.loads(out.getvalue())["candidates"][0]
    assert set(first["cost_perf"]) == {"cost_tokens", "benefit_tokens", "ratio", "verdict"}


def test_promote_rejects_non_portable_candidate(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    data = tmp_path / "data"
    for _ in range(2):
        self_improve.record_observation(repo_root=repo, pattern_id="local-path", trigger="Build",
                                        learning="Run make in /home/pepe/repo/.", domain="workflow",
                                        plugin_data_dir=data)
    result = self_improve.promote_candidate(repo, "local-path", confirmed=True, plugin_data_dir=data)
    assert result.status == self_improve.STATUS_NOT_FOUND and not result.promoted
