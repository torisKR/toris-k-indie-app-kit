"""CI entrypoint: intentionally pending sample must never be treated as approved."""
import json
from pathlib import Path
import subprocess
import sys

REPO = Path(__file__).resolve().parents[1]


def main():
    checks = []
    for command in ("check", "plan"):
        proc = subprocess.run([
            sys.executable, "-B", "-m", "kindie_kit", command,
            "--workspace", "examples/workspace", "--manifest", "manifest.json",
            "--output", "json",
        ], cwd=REPO, capture_output=True, text=True, encoding="utf-8", timeout=20)
        if proc.returncode != 1 or proc.stderr:
            raise SystemExit(f"Expected deliberate findings for {command}; got exit {proc.returncode}")
        report = json.loads(proc.stdout)
        if (
            report.get("release_approved") is not False
            or report.get("status") != "findings"
            or report.get("summary", {}).get("findings") != 5
            or {f["code"] for f in report["findings"]} != {"asset_review_not_complete", "test_not_passed"}
        ):
            raise SystemExit(f"Unexpected sample report: {command}")
        if command == "plan":
            if len(report["plans"]) != 3 or any(
                [g["gate"] for g in p["manual_gates"]] != ["store_readiness", "publication", "transfer"]
                or any(g["state"] != "manual_required" for g in p["manual_gates"])
                for p in report["plans"]
            ):
                raise SystemExit("Sample plan is not manual-only")
        checks.append(command)
    print("Sample commands verified: " + ", ".join(checks) + "; 5 expected findings each; 0 release approvals.")


if __name__ == "__main__":
    main()
