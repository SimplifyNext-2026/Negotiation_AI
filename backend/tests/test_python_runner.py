"""Exercise the real dependency-free npm Python entrypoint, including on Windows."""
import shutil
import subprocess
from pathlib import Path

import pytest


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is required for npm commands")
def test_runner_preserves_arguments_exit_status_and_project_cwd(tmp_path):
    root = Path(__file__).resolve().parents[2]
    runner = root / "scripts" / "python.mjs"
    result = subprocess.run(
        [shutil.which("node"), str(runner), "-c",
         "import sys; from pathlib import Path; assert Path.cwd() == Path(sys.argv[1]); "
         "assert sys.argv[2] == 'argument with spaces'; sys.exit(7)", str(root), "argument with spaces"],
        cwd=tmp_path, capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 7, result.stderr
    assert result.stdout == ""
