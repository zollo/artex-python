"""The scripts under examples/ are documentation that has to keep working."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
EXPORT = "/exploration/findings/export"


def load(name: str):
    spec = importlib.util.spec_from_file_location(name, EXAMPLES / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def env(fake, monkeypatch):
    monkeypatch.setenv("ARTEX_URL", fake.url)
    monkeypatch.setenv("ARTEX_TOKEN", "tok")
    monkeypatch.delenv("ARTEX_PASSWORD", raising=False)
    return fake


def test_library_example_exports_everything(env, tmp_path, capsys):
    disposition = {"Content-Disposition": 'attachment; filename="f.csv"'}
    env.add("GET", EXPORT, b"id,title\n1,x\n", headers=disposition)
    assert load("export_findings").main(["--format", "csv", "--out", str(tmp_path)]) == 0
    assert (tmp_path / "f.csv").read_bytes() == b"id,title\n1,x\n"
    assert env.last.query == {"format": ["csv"], "scope": ["all"]}
    assert env.last.headers["authorization"] == "Bearer tok"


def test_library_example_filters_and_selects(env, tmp_path):
    env.add("GET", EXPORT, {"findings": []})
    example = load("export_findings")
    assert example.main(["--task", "3", "--severity", "high", "--out", str(tmp_path / "a.json")]) == 0
    assert env.last.query == {"format": ["json"], "scope": ["filtered"], "task": ["3"], "severity": ["high"]}
    assert example.main(["--ids", "17", "18", "--out", str(tmp_path / "b.json")]) == 0
    assert env.last.query == {"format": ["json"], "scope": ["selected"], "ids": ["17,18"]}


def test_library_example_logs_in_with_a_password(env, tmp_path, monkeypatch):
    monkeypatch.delenv("ARTEX_TOKEN")
    monkeypatch.setenv("ARTEX_PASSWORD", "pw")
    env.add("POST", "/auth/login", {"token": "fresh"})
    env.add("GET", EXPORT, {"findings": []})
    assert load("export_findings").main(["--out", str(tmp_path / "f.json")]) == 0
    assert env.sent("POST", "/auth/login")[0].json == {"username": "ARTEX", "password": "pw"}
    assert env.last.headers["authorization"] == "Bearer fresh"


def test_library_example_reports_a_server_error(env, tmp_path, capsys):
    env.add("GET", EXPORT, {"error": "bad format"}, status=400)
    assert load("export_findings").main(["--out", str(tmp_path / "f.json")]) == 1
    assert "bad format" in capsys.readouterr().err


def test_raw_example(env, tmp_path, monkeypatch):
    monkeypatch.delenv("ARTEX_TOKEN")
    monkeypatch.setenv("ARTEX_PASSWORD", "pw")
    env.add("POST", "/auth/login", {"token": "fresh"})
    env.add("GET", EXPORT, b"PK-zip-bytes")
    raw = load("export_findings_raw")
    out = tmp_path / "picked.zip"
    assert raw.main(["md-zip", str(out), "ids=17,18"]) == 0
    assert out.read_bytes() == b"PK-zip-bytes"
    assert env.last.query == {"format": ["md-zip"], "scope": ["selected"], "ids": ["17,18"]}
    assert env.last.headers["authorization"] == "Bearer fresh"
    assert raw.main(["csv", str(out), "task=3"]) == 0
    assert env.last.query == {"format": ["csv"], "scope": ["filtered"], "task": ["3"]}
    assert raw.main(["csv"]) == 2


def test_library_example_creates_a_new_output_directory(env, tmp_path):
    env.add("GET", EXPORT, {"findings": []})
    target = tmp_path / "reports" / "today"
    assert load("export_findings").main(["--out", f"{target}/"]) == 0
    assert (target / "findings.json").is_file()


def test_examples_ask_for_credentials(env, tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("ARTEX_TOKEN")
    assert load("export_findings").main(["--out", str(tmp_path / "f.json")]) == 2
    assert "ARTEX_PASSWORD" in capsys.readouterr().err
    with pytest.raises(SystemExit, match="ARTEX_PASSWORD"):
        load("export_findings_raw").main(["csv", str(tmp_path / "f.csv")])
    assert env.requests == []


def test_raw_example_accepts_an_api_suffix_and_reports_an_unreachable_server(env, tmp_path, monkeypatch):
    env.add("GET", EXPORT, b"x")
    monkeypatch.setenv("ARTEX_URL", env.url + "/api/")
    assert load("export_findings_raw").main(["csv", str(tmp_path / "f.csv")]) == 0
    assert env.last.path == "/api" + EXPORT

    monkeypatch.setenv("ARTEX_URL", "http://127.0.0.1:1")
    with pytest.raises(SystemExit, match="cannot reach"):
        load("export_findings_raw").main(["csv", str(tmp_path / "f.csv")])
