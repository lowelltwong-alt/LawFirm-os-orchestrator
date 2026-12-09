from __future__ import annotations

import json
from pathlib import Path

from scripts import quickstart_demo


def _run(tmp_path: Path) -> dict:
    code, report = quickstart_demo.run_demo(
        quickstart_demo.DEFAULT_INPUT,
        quickstart_demo.DEFAULT_SUBSTRATE,
        tmp_path / "out",
    )
    assert code == 0, report
    return report


def test_quickstart_demo_builds_a_verifiable_evidence_packet(tmp_path: Path) -> None:
    report = _run(tmp_path)
    packet_dir = Path(report["packet_dir"])

    assert report["status"] == "ok"
    assert report["integrity_problems"] == []
    assert quickstart_demo.verify_packet(packet_dir) == []
    assert report["packet"]["synthetic"] is True
    assert report["packet"]["human_review_required"] is True
    assert report["summary"]["lake"]["attempted"] is False
    assert "packet.json" in report["packet_files"]
    assert report["ledger_steps_for_run"] > 0


def test_quickstart_demo_detects_an_edited_packet_file(tmp_path: Path) -> None:
    report = _run(tmp_path)

    assert report["tamper_detected"] is True
    assert any(
        quickstart_demo.TAMPER_TARGET in problem for problem in report["tamper_problems"]
    )
    # The tamper check works on a scratch copy; the real packet stays intact.
    assert quickstart_demo.verify_packet(Path(report["packet_dir"])) == []


def test_verify_packet_reports_added_and_missing_files(tmp_path: Path) -> None:
    report = _run(tmp_path)
    packet_dir = Path(report["packet_dir"])

    (packet_dir / "unlisted.json").write_text("{}", encoding="utf-8")
    (packet_dir / "policy_gate.json").unlink()
    problems = quickstart_demo.verify_packet(packet_dir)

    assert any(problem.startswith("unlisted.json") for problem in problems)
    assert any(problem.startswith("policy_gate.json") for problem in problems)


def test_quickstart_demo_cli_prints_plain_text_and_json(tmp_path: Path, capsys) -> None:
    assert quickstart_demo.main(["--out", str(tmp_path / "text")]) == 0
    text = capsys.readouterr().out
    assert "Evidence packet" in text
    assert "tampering detected" in text

    assert quickstart_demo.main(["--out", str(tmp_path / "json"), "--stdout", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "ok"
