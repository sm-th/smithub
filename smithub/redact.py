"""Secrets in captured text, found by gitleaks, to cut out before anything reaches a model."""

import json
import shlex
import subprocess
import tempfile
from pathlib import Path


def secrets_in(texts, gitleaks):
    """Strings gitleaks reports as secrets in any of the texts; gitleaks is the command to run it."""
    with tempfile.TemporaryDirectory() as tmp:
        for k, text in enumerate(texts):
            Path(tmp, f"{k}.txt").write_text(text, encoding="utf-8")
        report = Path(tmp, "report.json")
        # --exit-code 0: finding secrets is a normal result, so any other exit is a failed scan.
        run = subprocess.run(shlex.split(gitleaks) + ["detect", "--no-git", "--no-banner", "--exit-code", "0",
                                                      "--source", tmp, "--report-format", "json",
                                                      "--report-path", str(report)],
                             capture_output=True, text=True)
        if run.returncode or not report.exists():
            raise RuntimeError(f"gitleaks failed (exit {run.returncode}): {run.stderr[-500:]}")
        found = json.loads(report.read_text())
        if not isinstance(found, list):
            raise RuntimeError("gitleaks wrote an unexpected report")
    return {f["Secret"] for f in found if f.get("Secret")}


def cutter(secrets):
    """A function that replaces every found secret in a text with "[secret]"."""
    ordered = sorted(secrets, key=len, reverse=True)

    def cut(text):
        for secret in ordered:
            text = text.replace(secret, "[secret]")
        return text
    return cut
