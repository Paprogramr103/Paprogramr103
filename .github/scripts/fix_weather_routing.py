#!/usr/bin/env python3
"""Harden MYRA 7 Weather intent routing and prevent silent city substitution."""
from pathlib import Path
import sys

root = Path(sys.argv[1] if len(sys.argv) > 1 else "myra-source")

def replace_once(path: str, old: str, new: str) -> None:
    target = root / path
    source = target.read_text(encoding="utf-8")
    if new in source:
        return
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"Weather patch precondition failed for {path}: expected one match, found {count}")
    target.write_text(source.replace(old, new, 1), encoding="utf-8")

planner = "app/src/main/java/com/myra/assistant/ai/tools/AssistantPlanner.kt"
replace_once(
    planner,
    'clause.contains("मौसम") || clause.contains("तापमान") -> {',
    'clause.contains("मौसम") || clause.contains("तापमान") || clause.contains("वेदर") -> {',
)
replace_once(
    planner,
    'weather|mausam|temperature|in|of|ka|ki|batao|check|kaisa|hai|aaj',
    'weather|mausam|temperature|in|of|ka|ki|batao|check|kaisa|hai|aaj|today|current|abhi',
)
replace_once(
    planner,
    'मौसम|तापमान|का|की|आज|कैसा|है|बताओ',
    'मौसम|तापमान|वेदर|का|की|आज|अभी|कैसा|है|बताओ|बता दो',
)
replace_once(
    planner,
    '"Current/Delhi"',
    '"Current location (permission required)"',
)
replace_once(
    planner,
    'lower.contains("news") || lower.contains("khabar") || lower.contains("headlines") ||',
    'lower.contains("news") || lower.contains("khabar") || lower.contains("headlines") || lower.contains("samachar") ||',
)
replace_once(
    planner,
    'clause.contains("खबर") || clause.contains("समाचार") ||',
    'clause.contains("खबर") || clause.contains("समाचार") || clause.contains("अखबार") ||',
)

weather = "app/src/main/java/com/myra/assistant/ai/tools/WebSearchAndNewsTool.kt"
replace_once(
    weather,
    'val city = rawCity.trim().ifEmpty { "New Delhi" }',
    '''val city = rawCity.trim()
        if (city.isBlank()) return@withContext AiToolResult(
            "Weather",
            "Location Needed",
            "Please tell me a city name or enable location permission. MYRA will not assume a default city.",
            isLiveNetwork = false,
        )''',
)

tabs = "app/src/main/java/com/myra/assistant/ui/screens/ToolsMemoryTabs.kt"
replace_once(
    tabs,
    'onClick = { onFetchWeather(queryInput.ifBlank { "New Delhi" }) }',
    'onClick = { onFetchWeather(queryInput.trim()) }',
)

print("Weather routing hardening applied: Hindi/Hinglish phrases recognized; blank city now requests a city instead of silently reporting New Delhi.")
