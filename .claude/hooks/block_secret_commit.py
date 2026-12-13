"""Claude Code PreToolUse hook: block `git commit` when staged changes contain a Google API key.

Reads the hook event JSON on stdin. Exit 2 blocks the tool call and shows stderr to Claude.
"""

import json
import re
import subprocess
import sys

KEY = re.compile(r"AIza[0-9A-Za-z_\-]{35}")


def main() -> int:
    event = json.load(sys.stdin)
    command = event.get("tool_input", {}).get("command", "")
    if not re.search(r"\bgit\b.*\bcommit\b", command):
        return 0
    diffs = [["git", "diff", "--cached"]]
    if re.search(r"\s(-a|--all|-am)\b", command):  # commit -a also takes unstaged tracked changes
        diffs.append(["git", "diff"])
    cwd = event.get("cwd") or None
    for args in diffs:
        out = subprocess.run(args, capture_output=True, text=True, cwd=cwd).stdout
        added = [line for line in out.splitlines() if line.startswith("+") and not line.startswith("+++")]
        if any(KEY.search(line) for line in added):
            print("커밋 차단: 변경에 Google API 키(AIza…)가 있습니다. 키는 .env나 Secrets에만 두세요.", file=sys.stderr)
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
