"""RF-14: el repo no nombra a proyectos consumidores (consumer_refs.py)."""

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import audit_plugin_parity  # noqa: E402
import consumer_refs as cr  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[3]


def _repo(tmp_path: Path, terms) -> Path:
    (tmp_path / ".git").mkdir()
    (tmp_path / ".governance").mkdir()
    (tmp_path / ".governance" / "aagy.json").write_text(json.dumps({"consumer_refs": terms}), encoding="utf-8")
    return tmp_path


def test_without_terms_it_skips(tmp_path, monkeypatch):
    monkeypatch.delenv("AAGY_ENV_DIR", raising=False)
    (tmp_path / ".git").mkdir()
    (tmp_path / "a.md").write_text("cualquier cosa", encoding="utf-8")
    assert cr.audit(tmp_path) == ((), [])
    assert cr.main(["--repo", str(tmp_path)]) == 0


def test_finds_terms_case_insensitive_and_skips_declaring_file(tmp_path, monkeypatch):
    monkeypatch.delenv("AAGY_ENV_DIR", raising=False)
    repo = _repo(tmp_path, ["MiProyecto"])
    (repo / "skills").mkdir()
    (repo / "skills" / "x.md").write_text("linea\nusa miproyecto aquí\n", encoding="utf-8")
    (repo / "bin.dat").write_bytes(b"\0miproyecto")
    terms, hits = cr.audit(repo)
    assert terms == ("MiProyecto",)
    assert [(h.path, h.line) for h in hits] == [("skills/x.md", 2)]
    assert cr.main(["--repo", str(repo)]) == 1


def test_env_layer_terms_are_added(tmp_path, monkeypatch):
    env_dir = tmp_path / "env"
    (env_dir / "aagy").mkdir(parents=True)
    (env_dir / "aagy" / "env.json").write_text(json.dumps({"consumer_refs": ["mi-host"]}), encoding="utf-8")
    monkeypatch.setenv("AAGY_ENV_DIR", str(env_dir))
    (tmp_path / "repo").mkdir()
    repo = _repo(tmp_path / "repo", ["a"])
    assert cr.declared_terms(repo) == ("a", "mi-host")


def test_parity_audit_flags_plugin_trees_only(tmp_path, monkeypatch):
    monkeypatch.delenv("AAGY_ENV_DIR", raising=False)
    repo = _repo(tmp_path, ["secreto"])
    (repo / "doc").mkdir()
    (repo / "doc" / "n.md").write_text("secreto", encoding="utf-8")
    (repo / "agents").mkdir()
    (repo / "agents" / "a.md").write_text("secreto", encoding="utf-8")
    found: list = []
    audit_plugin_parity._check_consumer_refs(repo, found)
    assert len(found) == 1 and "agents/a.md:1" in found[0]


def test_this_repo_has_no_hits_and_does_not_version_the_term_list(monkeypatch):
    """DOC-17 / P-04: la lista concreta vive en env.json; el repo solo lleva los patrones genéricos."""
    monkeypatch.delenv("AAGY_ENV_DIR", raising=False)
    data = json.loads((REPO_ROOT / ".governance" / "aagy.json").read_text(encoding="utf-8"))
    assert "consumer_refs" not in data
    _terms, hits = cr.audit(REPO_ROOT)
    assert hits == [], hits[:5]


def _generic(tmp_path: Path, rel: str, text: str) -> list:
    path = tmp_path / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return [h.term for h in cr.scan(tmp_path, [], generic=True)]


def test_generic_patterns_work_without_env_layer(tmp_path, monkeypatch):
    """CA-05: el control sigue activo en CI, sin AAGY_ENV_DIR ni términos declarados."""
    monkeypatch.delenv("AAGY_ENV_DIR", raising=False)
    (tmp_path / ".git").mkdir()
    (tmp_path / "doc").mkdir()
    (tmp_path / "doc" / "s.md").write_text(
        "C:\\Users\\pepe\\x\n/home/pepe/app\nsesión 0df01722-74cb-4bc6-baf6-9665a75a5357\nnas.lan\nx.duckdns.org\n",
        encoding="utf-8",
    )
    terms, hits = cr.audit(tmp_path)
    assert terms == ()
    assert [(h.line, h.term) for h in hits] == [
        (1, "ruta-de-usuario"), (2, "ruta-de-usuario"), (3, "uuid-de-sesion"), (4, "dominio-privado"), (5, "dominio-privado"),
    ]
    assert cr.main(["--repo", str(tmp_path)]) == 1


def test_generic_patterns_ignore_placeholders_fixtures_and_code_uuids(tmp_path):
    assert _generic(tmp_path, "a.md", "C:\\Users\\<user>\\x  /home/user/x  /Users/you/x  ~/.gemini\n") == []
    assert _generic(tmp_path, "scripts/py/tests/t.py", "'/home/pepe/x'\n") == []
    assert _generic(tmp_path, "scripts/py/m.py", "ID = '0df01722-74cb-4bc6-baf6-9665a75a5357'\n") == []


def test_windows_paths_match_either_separator(tmp_path):
    (tmp_path / "doc.md").write_text("ruta d:/RutaX/x\n", encoding="utf-8")
    hits = cr.scan(tmp_path, ["D:\\RutaX"])
    assert [h.term for h in hits] == ["D:\\RutaX"]
