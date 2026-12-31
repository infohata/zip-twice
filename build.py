#!/usr/bin/env python3
"""Refresh the measurement data embedded in the standalone index.html."""
import json
import re
from pathlib import Path

root = Path(__file__).resolve().parent
data = json.loads((root / "data.json").read_text(encoding="utf-8"))
path = root / "index.html"
html = path.read_text(encoding="utf-8")
embedded = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", chr(92) + "u003c")
pattern = r'(<script id="measurement-data" type="application/json">).*?(</script>)'
html, count = re.subn(pattern, lambda m: m.group(1) + embedded + m.group(2), html, flags=re.S)
if count != 1:
    raise SystemExit("Embedded data element not found")
path.write_text(html, encoding="utf-8")
print("Updated", path.name)
