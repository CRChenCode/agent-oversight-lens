from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


def test_cli_fails_closed_without_explicit_authorization(tmp_path):
    output = tmp_path / "must_not_exist"
    env = {**os.environ, "PYTHONPATH": "src"}
    result = subprocess.run(
        [sys.executable, "scripts/run_cct_rp_agent_harness.py", "--output-dir", str(output)],
        capture_output=True,
        text=True,
        env=env,
    )
    assert result.returncode == 2
    assert "--execute-authorized" in result.stderr
    assert not output.exists()

