"""Fail when Cisco's MCP scanner finds a tool unsafe, or did not look at every tool.

The scanner's own exit code is not relied on: its JSON report is read instead.
  python mcp_check.py REPORT.json TOOL [TOOL ...]
"""

import json
import sys
from pathlib import Path


def problems(results: list[dict], expected: list[str]) -> list[str]:
    seen = {r.get("tool_name") for r in results}
    out = [f"{name}: not scanned" for name in expected if name not in seen]
    for r in results:
        if r.get("status") != "completed" or r.get("is_safe") is not True:
            out.append(f"{r.get('tool_name')}: {json.dumps(r.get('findings'))}")
    return out


def main() -> None:
    path, *expected = sys.argv[1:]
    report = Path(path)
    if not report.exists():
        sys.exit("the scanner wrote no report: see its messages above")
    found = problems(json.loads(report.read_text(encoding="utf-8")), expected)
    print("\n".join(found) if found else f"safe: {', '.join(expected)}")
    sys.exit(1 if found else 0)


if __name__ == "__main__":
    main()
