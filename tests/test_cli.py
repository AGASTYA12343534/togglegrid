import json

import pytest
from helpers import ROOT, flag, rules

from app.cli import main

DEMO = str(ROOT / "examples" / "demo.json")


def test_check(capsys):
    assert main(["check", DEMO]) == 0
    assert "5 flags" in capsys.readouterr().out


def test_eval_prints_the_route(capsys):
    assert main(["eval", DEMO, "new-checkout", "--user", "u", "--attr", "plan=internal"]) == 0
    out = capsys.readouterr().out
    assert "=> on" in out
    assert "rule=staff" in out


def test_eval_json_and_typed_attrs(capsys):
    args = ["--user", "amara", "--attr", "country=IN", "--attr", "app_ver=4", "--json"]
    assert main(["eval", DEMO, "new-checkout", *args]) == 0
    assert json.loads(capsys.readouterr().out)["rule"] == "india-half"


def test_eval_emoji_flag(capsys):
    assert main(["eval", DEMO, "🚀-limits", "--user", "नमस्ते"]) == 0
    assert "timeout_ms" in capsys.readouterr().out


def test_eval_errors():
    assert main(["eval", DEMO, "nope", "--user", "u"]) == 1
    with pytest.raises(SystemExit):
        main(["eval", DEMO, "new-checkout", "--attr", "novalue"])


def test_ramp_only_adds_users(capsys):
    assert main(["ramp", DEMO, "new-checkout", "--users", "500"]) == 0
    rows = [line.split() for line in capsys.readouterr().out.splitlines()[2:]]
    assert rows[0][1] == "0"
    assert rows[-1][1] == "500"
    assert all(row[3:] == ["0", "0"] for row in rows)


def test_ramp_errors():
    assert main(["ramp", DEMO, "nope"]) == 1
    assert main(["ramp", DEMO, "one-tap-pay"]) == 1


def test_bad_files(tmp_path, capsys):
    assert main(["check", str(tmp_path / "missing.json")]) == 2
    path = tmp_path / "bad.json"
    path.write_text("{", encoding="utf-8")
    assert main(["check", str(path)]) == 2
    path.write_text(json.dumps(rules(f=flag(off="nope"))), encoding="utf-8")
    assert main(["check", str(path)]) == 2
    assert "flags.f.off" in capsys.readouterr().err
