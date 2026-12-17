#!/usr/bin/env python3
from pathlib import Path
import sys
root = Path(sys.argv[1] if len(sys.argv) > 1 else "myra-source")
path = root / "app/src/main/java/com/myra/assistant/ai/tools/AssistantPlanner.kt"
if not path.is_file():
    raise SystemExit(f"Planner source missing: {path}")
lines = path.read_text(encoding="utf-8").splitlines()
needles = ("PlannedTaskKind.NEWS", "PlannedTaskKind.SEARCH_MEMORY", "समाचार", "न्यूज", "न्यूज़", "what do you remember", "kya yaad")
hits = [i for i, line in enumerate(lines) if any(n in line for n in needles)]
print("=== AssistantPlanner routing anchors (read-only diagnostic) ===")
shown = set()
for hit in hits:
    start, end = max(0, hit - 8), min(len(lines), hit + 14)
    if any(i in shown for i in range(start, end)): continue
    shown.update(range(start, end))
    print(f"--- lines {start + 1}-{end} ---")
    for i in range(start, end): print(f"{i + 1}: {lines[i]}")
if not hits: print("No known NEWS/MEMORY routing anchors found.")
