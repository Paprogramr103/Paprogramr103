#!/usr/bin/env python3
from pathlib import Path
import re

root = Path("myra-source")
terms = [
    "nethunter", "net hunter", "kali linux", "kali-linux",
    "offlinewake", "offline wake", "offline model", "offline mode",
    "full offline", "vosk", "offline_ai", "offline ai"
]
extensions = {".kt", ".java", ".xml", ".gradle", ".kts", ".json", ".properties", ".txt"}
out = []
for p in sorted(root.rglob("*")):
    if not p.is_file() or p.suffix.lower() not in extensions:
        continue
    try:
        lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()
    except OSError:
        continue
    hits = []
    for n, line in enumerate(lines, 1):
        low = line.lower()
        found = [t for t in terms if t in low]
        if found:
            hits.append((n, ",".join(found), line.strip()[:260]))
    if hits:
        out.append(f"FILE: {p.relative_to(root)}")
        for n, found, line in hits[:60]:
            out.append(f"  {n}: [{found}] {line}")
        if len(hits) > 60:
            out.append(f"  ... {len(hits)-60} additional matching lines omitted")
report = "\n".join(out) if out else "No matching source references found."
Path("myra-source-audit.txt").write_text(report, encoding="utf-8")
print(report[:24000])
