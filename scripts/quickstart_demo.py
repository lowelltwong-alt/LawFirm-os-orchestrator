"""One-command quickstart: classify a synthetic event and inspect its evidence packet.

The demo runs the existing ``classify-exception`` command in its documented
``local-fixture`` mode, so it works from a single clone with no sibling repo,
no network, no model call, and no real data. It then re-verifies every file
hash in the evidence packet and shows that editing one file is detected.

Everything is written under ``.lawfirm-os-orchestrator/quickstart`` (ignored
by git) unless ``--out`` says otherwise.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from lawfirm_os_orchestrator.cli import build_parser  # noqa: E402
from lawfirm_os_orchestrator.commands.classify_exception import (  # noqa: E402
    run as run_classify_exception,
)
from lawfirm_os_orchestrator.evidence.packet import packet_content_hash  # noqa: E402
from lawfirm_os_orchestrator.util.hashing import sha256_file  # noqa: E402

DEFAULT_INPUT = REPO_ROOT / "examples" / "synthetic_exception_event.json"
DEFAULT_SUBSTRATE = REPO_ROOT / "tests" / "fixtures" / "substrate"
DEFAULT_OUT = REPO_ROOT / ".lawfirm-os-orchestrator" / "quickstart"
TAMPER_TARGET = "classification_result.json"


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def verify_packet(packet_dir: Path) -> list[str]:
    """Return a list of integrity problems; an empty list means the packet is intact.

    Checks that every file listed in ``manifest.json`` still has the recorded
    SHA-256, that no unlisted file was added, and that ``packet.json`` still
    hashes to the ``packet_hash`` it carries.
    """
    problems: list[str] = []
    manifest = _read_json(packet_dir / "manifest.json")
    recorded: dict[str, str] = manifest["files"]

    for name, expected in sorted(recorded.items()):
        path = packet_dir / name
        if not path.is_file():
            problems.append(f"{name}: listed in manifest but missing")
        elif sha256_file(path) != expected:
            problems.append(f"{name}: content does not match recorded hash")

    on_disk = {
        child.name
        for child in packet_dir.iterdir()
        if child.is_file() and child.name != "manifest.json"
    }
    for name in sorted(on_disk - set(recorded)):
        problems.append(f"{name}: present on disk but not in manifest")

    packet = _read_json(packet_dir / "packet.json")
    if packet_content_hash(packet) != packet.get("packet_hash"):
        problems.append("packet.json: packet_hash does not match packet content")
    if manifest.get("packet_hash") != packet.get("packet_hash"):
        problems.append("manifest.json: packet_hash differs from packet.json")
    return problems


def tamper_check(packet_dir: Path, scratch_dir: Path) -> list[str]:
    """Edit one file in a scratch copy of the packet and return what verification reports."""
    if scratch_dir.exists():
        shutil.rmtree(scratch_dir)
    shutil.copytree(packet_dir, scratch_dir)
    target = scratch_dir / TAMPER_TARGET
    edited = _read_json(target)
    edited["severity"] = "low"
    edited["notes"] = "edited after the run"
    target.write_text(json.dumps(edited, indent=2) + "\n", encoding="utf-8")
    return verify_packet(scratch_dir)


def run_demo(input_path: Path, substrate: Path, out_dir: Path) -> tuple[int, dict[str, Any]]:
    args = build_parser().parse_args(
        [
            "classify-exception",
            "--input",
            str(input_path),
            "--substrate",
            str(substrate),
            "--agent-control-source",
            "local-fixture",
            "--lake-mode",
            "disabled",
            "--ledger-dir",
            str(out_dir / "ledger"),
            "--packet-out",
            str(out_dir / "runs"),
        ]
    )
    code, summary = run_classify_exception(args)
    report: dict[str, Any] = {"status": summary.get("status"), "summary": summary}
    if code != 0:
        return code, report

    packet_dir = Path(summary["evidence_packet_path"])
    packet = _read_json(packet_dir / "packet.json")
    manifest = _read_json(packet_dir / "manifest.json")
    ledger_path = Path(summary["ledger_path"])
    ledger_lines = [
        line for line in ledger_path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]
    run_ledger_steps = [
        entry for entry in map(json.loads, ledger_lines) if entry.get("run_id") == packet["run_id"]
    ]

    integrity_problems = verify_packet(packet_dir)
    tamper_problems = tamper_check(packet_dir, out_dir / "tamper-check")

    report.update(
        {
            "packet_dir": str(packet_dir),
            "ledger_path": str(ledger_path),
            "ledger_steps_for_run": len(run_ledger_steps),
            "event": _read_json(input_path),
            "packet": packet,
            "packet_files": sorted(manifest["files"]),
            "packet_hash": manifest["packet_hash"],
            "integrity_problems": integrity_problems,
            "tamper_detected": bool(tamper_problems),
            "tamper_problems": tamper_problems,
        }
    )
    ok = not integrity_problems and bool(tamper_problems)
    report["status"] = "ok" if ok else "integrity_check_failed"
    return (0 if ok else 1), report


def _display_path(path: str) -> str:
    try:
        return str(Path(path).resolve().relative_to(Path.cwd().resolve()))
    except ValueError:
        return path


def render_text(report: dict[str, Any]) -> str:
    if "packet" not in report:
        return "Demo run failed before a packet was built:\n" + json.dumps(
            report["summary"], indent=2
        )

    packet = report["packet"]
    proposal = packet["proposal"]
    event = report["event"]
    lock = packet["contract_lock"]
    lines = [
        "LawFirm OS Orchestrator quickstart (synthetic data, no network, no model call)",
        "",
        "1. Input: one synthetic exception event",
        f"   id:       {event['input_id']}",
        f"   summary:  {event['payload']['summary']}",
        f"   facts:    {'; '.join(event['payload']['observed_facts'])}",
        "",
        "2. Proposal from the deterministic mock classifier (a proposal, never a decision)",
        f"   route:        {proposal['route_id']}",
        f"   event class:  {proposal['event_class']}",
        f"   severity:     {proposal['severity']}",
        f"   confidence:   {proposal['confidence']}",
        f"   human review required: {'yes' if packet['human_review_required'] else 'no'}",
        "",
        "3. Gates the run had to pass",
    ]
    for decision in packet.get("authz_decisions", []):
        lines.append(f"   [{decision['result']}] {decision['gate']} ({decision['reason_code']})")
    for result in packet.get("validation_results", []):
        lines.append(f"   [{result['status']}] {result['validator']}")
    lines += [
        "",
        "4. Contract pin the proposal was validated against",
        f"   contract repo:  {lock['contract_repo']}",
        f"   pinned commit:  {lock['contract_sha']}",
        f"   manifest hash:  {packet['manifest_hash']}",
        "",
        "5. Evidence packet",
        f"   directory:    {_display_path(report['packet_dir'])}",
        f"   files:        {len(report['packet_files'])} hashed files plus manifest.json",
        f"   packet hash:  {report['packet_hash']}",
        f"   ledger:       {_display_path(report['ledger_path'])} "
        f"({report['ledger_steps_for_run']} append-only steps for this run)",
        "",
        "6. Integrity",
    ]
    if report["integrity_problems"]:
        lines.append("   FAILED: the packet does not match its manifest")
        lines += [f"     - {problem}" for problem in report["integrity_problems"]]
    else:
        lines.append("   Re-hashed every file against manifest.json: all match.")
    if report["tamper_detected"]:
        lines.append(
            f"   Edited {TAMPER_TARGET} in a scratch copy and re-verified: tampering detected."
        )
        lines += [f"     - {problem}" for problem in report["tamper_problems"]]
    else:
        lines.append("   FAILED: an edited scratch copy was not detected")
    lines += [
        "",
        "Open packet.json in the packet directory to read the full record.",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--substrate", type=Path, default=DEFAULT_SUBSTRATE)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--stdout", choices=["text", "json"], default="text")
    args = parser.parse_args(argv)

    code, report = run_demo(args.input, args.substrate, args.out)
    if args.stdout == "json":
        print(json.dumps(report, indent=2))
    else:
        print(render_text(report))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
