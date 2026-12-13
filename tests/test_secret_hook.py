import json
import subprocess
import sys
from pathlib import Path

HOOK = Path(__file__).resolve().parent.parent / ".claude" / "hooks" / "block_secret_commit.py"
FAKE_KEY = "AI" + "za" + "x" * 35  # built at runtime so this file never holds a key-shaped string


def run_hook(command: str, cwd: Path) -> int:
    event = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(cwd)}
    return subprocess.run([sys.executable, str(HOOK)], input=json.dumps(event), text=True, capture_output=True).returncode


def test_blocks_staged_key_and_allows_clean(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "a.py").write_text("x = 1\n")
    subprocess.run(["git", "add", "a.py"], cwd=tmp_path, check=True)
    assert run_hook("git commit -m ok", tmp_path) == 0
    (tmp_path / "a.py").write_text(f"KEY = '{FAKE_KEY}'\n")
    subprocess.run(["git", "add", "a.py"], cwd=tmp_path, check=True)
    assert run_hook("git commit -m leak", tmp_path) == 2
    assert run_hook("git status", tmp_path) == 0
