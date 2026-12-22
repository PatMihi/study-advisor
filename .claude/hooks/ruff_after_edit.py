"""Format and lint a Python file right after Claude edits it.

Claude Code passes the tool call as JSON on stdin. Exit code 2 sends stderr back to Claude,
so it sees any problem Ruff could not fix by itself.
"""

import json
import subprocess
import sys
from pathlib import Path

path = Path(json.load(sys.stdin).get("tool_input", {}).get("file_path", ""))
root = Path(__file__).resolve().parents[2]
if path.suffix != ".py" or not path.is_file() or not path.resolve().is_relative_to(root):
    sys.exit(0)

subprocess.run(["ruff", "format", "--quiet", str(path)], cwd=root, check=False)
# F401 is not auto-fixed: an import is often added one edit before the code that uses it.
result = subprocess.run(
    ["ruff", "check", "--fix", "--unfixable", "F401", "--quiet", str(path)],
    cwd=root,
    check=False,
    capture_output=True,
    text=True,
    encoding="utf-8",
)
if result.returncode:
    print(result.stdout + result.stderr, file=sys.stderr)
    sys.exit(2)
