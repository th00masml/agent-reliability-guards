"""The two entry points that need no model."""
import json
from pathlib import Path

import demo
from eval import verify

ROOT = Path(__file__).resolve().parents[1]


def test_demo_shows_the_failure_the_catch_and_the_miss(capsys):
    demo.main()
    out = capsys.readouterr().out
    blocks = {b.split(":", 1)[0]: b for b in out.split("\n\n") if b[:1] == "v"}
    assert "nothing to catch" in blocks["v1"]
    for version in ("v2", "v3", "v5"):
        assert "reported by the guard" in blocks[version]
    assert "MISSED by the guard" in blocks["v4"]


def test_demo_never_reports_a_false_alarm(capsys):
    demo.main()
    assert "false alarm" not in capsys.readouterr().out


def test_saved_transcripts_give_the_numbers_in_results_json(capsys):
    code = verify.main(["--results", str(ROOT / "results.json"), "--runs", str(ROOT / "runs")])
    assert code == 0
    assert "all cells match" in capsys.readouterr().out


def test_verify_notices_a_changed_number(tmp_path):
    results = json.loads((ROOT / "results.json").read_text())
    results["cells"]["v2_guard"]["guard_fired_runs"] -= 1
    edited = tmp_path / "results.json"
    edited.write_text(json.dumps(results))
    assert verify.main(["--results", str(edited), "--runs", str(ROOT / "runs")]) == 1
