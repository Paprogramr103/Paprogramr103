#!/usr/bin/env python3
"""Route Hindi/Hinglish browser-search requests to MYRA's real web-search tool."""
from pathlib import Path
import sys

root = Path(sys.argv[1] if len(sys.argv) > 1 else "myra-source")
path = root / "app/src/main/java/com/myra/assistant/ai/tools/AssistantPlanner.kt"
source = path.read_text(encoding="utf-8")

old = '''            lower.startsWith("search ") || lower.contains("google ") || lower.contains("web search") ||
                lower.contains("sarkari yojana") || lower.contains("government scheme") ||
                clause.contains("सरकारी योजना") || clause.contains("खोजो") -> {
                val q = clause.replace(Regex("""(?i)\\b(web\\s+search|search|google|for|karo)\\b|खोजो"""), "").trim()
                PlannedStep(PlannedTaskKind.WEB_SEARCH, "Web search: $q", q.ifEmpty { clause })
            }
'''
new = '''            lower.startsWith("search ") || lower.contains("google ") || lower.contains("web search") ||
                lower.contains("browser") || lower.contains("search karo") || lower.contains("search karke") ||
                lower.contains("sarch") || lower.contains("sर्च") ||
                lower.contains("sarkari yojana") || lower.contains("government scheme") ||
                clause.contains("ब्राउज़र") || clause.contains("ब्राउजर") ||
                clause.contains("सर्च") || clause.contains("खोजो") || clause.contains("खोज") ||
                clause.contains("ढूंढो") || clause.contains("ढूँढो") || clause.contains("तलाश") ||
                clause.contains("सरकारी योजना") -> {
                val q = clause.replace(
                    Regex("""(?i)\\b(web\\s+search|search|browser|google|for|karo|karke|please|the)\\b|ब्राउज़र|ब्राउजर|को|सर्च|खोजो|खोज|ढूंढो|ढूँढो|तलाश|करके|करो|कर"""),
                    " ",
                ).replace(Regex("""\\s+"""), " ").trim()
                PlannedStep(PlannedTaskKind.WEB_SEARCH, "Web search: ${q.ifEmpty { clause }}", q.ifEmpty { clause })
            }
'''
if new in source:
    print("Hindi web-search routing already present; no change.")
elif source.count(old) == 1:
    path.write_text(source.replace(old, new, 1), encoding="utf-8")
    print("Added Hindi/Hinglish search/browser routing.")
else:
    raise SystemExit(f"Planner search routing anchor mismatch: {source.count(old)} matches")

main_vm = root / "app/src/main/java/com/myra/assistant/viewmodel/MainViewModel.kt"
vm_source = main_vm.read_text(encoding="utf-8")
vm_old = '''        if (lower.contains("aaj ki khabar") ||
            cleaned.contains("आज की खबर") ||
'''
vm_new = '''        if (lower.contains("aaj ki khabar") ||
            lower.contains("news") || lower.contains("headlines") ||
            lower.contains("khabar") || lower.contains("search") ||
            lower.contains("browser") || lower.contains("sarch") ||
            cleaned.contains("आज का न्यूज़") || cleaned.contains("आज का न्यूज") ||
            cleaned.contains("न्यूज़") || cleaned.contains("न्यूज") ||
            cleaned.contains("सर्च") || cleaned.contains("ब्राउज़र") ||
            cleaned.contains("ब्राउजर") || cleaned.contains("खोज") ||
            cleaned.contains("ढूंढ") || cleaned.contains("ढूँढ") ||
            cleaned.contains("आज की खबर") ||
'''
if vm_new not in vm_source:
    if vm_source.count(vm_old) != 1:
        raise SystemExit(f"MainViewModel explicit-brain intent anchor mismatch: {vm_source.count(vm_old)}")
    main_vm.write_text(vm_source.replace(vm_old, vm_new, 1), encoding="utf-8")
    print("Home/Live chat now routes Hindi News and browser-search intents to the real tool planner before Gemini Live.")
else:
    print("MainViewModel explicit-brain intent routing already patched.")

test = root / "app/src/test/java/com/myra/assistant/Phase25HindiSearchRoutingTest.kt"
test.parent.mkdir(parents=True, exist_ok=True)
test.write_text(r'''package com.myra.assistant

import com.myra.assistant.ai.tools.AssistantPlanner
import com.myra.assistant.ai.tools.PlannedTaskKind
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Test

class Phase25HindiSearchRoutingTest {
    @Test fun hindiSearchRequestsUseLiveWebSearchTool() {
        val first = AssistantPlanner.decompose("मुझे तुम बताओ ना सर्च करके").single()
        assertEquals(PlannedTaskKind.WEB_SEARCH, first.kind)
        assertFalse(first.argument.isBlank())

        val second = AssistantPlanner.decompose("तुम ब्राउज़र को सर्च करो").single()
        assertEquals(PlannedTaskKind.WEB_SEARCH, second.kind)
        assertFalse(second.argument.isBlank())
    }

    @Test fun hindiNewsRequestUsesNewsTool() {
        val news = AssistantPlanner.decompose("आज का न्यूज़ बताओ").single()
        assertEquals(PlannedTaskKind.NEWS, news.kind)
        assertEquals("Top India", news.argument)
    }
}
''', encoding="utf-8")
