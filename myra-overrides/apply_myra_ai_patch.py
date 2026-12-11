#!/usr/bin/env python3
from pathlib import Path

ROOT = Path("myra-source")
OVERRIDES = Path("myra-overrides")

def replace_once(relative, old, new):
    path = ROOT / relative
    if not path.is_file():
        raise SystemExit(f"Required source file missing: {relative}")
    source = path.read_text(encoding="utf-8")
    if new in source:
        print(f"Already patched: {relative}")
        return
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"Expected exactly one patch anchor in {relative}; found {count}. No unsafe edit made.")
    path.write_text(source.replace(old, new, 1), encoding="utf-8")
    print(f"Patched {relative}")

policy_source = OVERRIDES / "MyraKnowledgePolicy.kt"
if not policy_source.is_file():
    raise SystemExit("MYRA knowledge policy source is missing")
target_policy = ROOT / "app/src/main/java/com/myra/assistant/ai/MyraKnowledgePolicy.kt"
target_policy.parent.mkdir(parents=True, exist_ok=True)
target_policy.write_text(policy_source.read_text(encoding="utf-8"), encoding="utf-8")

replace_once(
    "app/src/main/java/com/myra/assistant/ai/GeminiLiveClient.kt",
    "                Critical rules:\n",
    "                $" + "{MyraKnowledgePolicy.SYSTEM_PROMPT}\n                Critical rules:\n",
)
replace_once(
    "app/src/main/java/com/myra/assistant/viewmodel/coordinators/AssistantBrainCoordinator.kt",
    "import com.myra.assistant.ai.tools.AssistantPlanner\n",
    "import com.myra.assistant.ai.MyraKnowledgePolicy\nimport com.myra.assistant.ai.tools.AssistantPlanner\n",
)
replace_once(
    "app/src/main/java/com/myra/assistant/viewmodel/coordinators/AssistantBrainCoordinator.kt",
    "                    val ai = geminiRest.generateText(memContext + fallback)",
    "                    val ai = geminiRest.generateText(\n                        prompt = memContext + \"User question: \" + fallback,\n                        systemHint = MyraKnowledgePolicy.SYSTEM_PROMPT,\n                    )",
)
replace_once(
    "app/src/main/java/com/myra/assistant/ai/tools/AssistantPlanner.kt",
    '            lower.startsWith("search ") || lower.contains("google ") || lower.contains("web search") -> {',
    '            lower.startsWith("search ") || lower.contains("google ") || lower.contains("web search") ||\n                lower.contains("browser se") || lower.contains("browser par") ||\n                lower.contains("internet par") || lower.contains("online search") ||\n                lower.contains("dhundo") || lower.contains("dhoondo") || lower.contains("khojo") -> {',
)
replace_once(
    "app/src/main/java/com/myra/assistant/ai/tools/AssistantPlanner.kt",
    'val q = clause.replace(Regex("""(?i)\\b(web\\s+search|search|google|for|karo)\\b"""), "").trim()',
    'val q = clause.replace(Regex("""(?i)\\b(web\\s+search|search|google|browser|internet|online|par|se|for|karo|dhundo|dhoondo|khojo)\\b"""), "").trim()',
)
replace_once(
replace_once(
    "app/src/main/java/com/myra/assistant/viewmodel/coordinators/SecurityCoordinator.kt",
    "            AdvisorActionType.NONE -> Unit",
    "            AdvisorActionType.OPEN_NETHUNTER_WIZARD -> onToast(\\"NetHunter setup wizard is not available in this build yet\\")\\n            AdvisorActionType.NONE -> Unit",
)
    "app/src/main/java/com/myra/assistant/viewmodel/MainViewModel.kt",
    """        return lower.startsWith("weather ") || lower.startsWith("mausam ") ||
            lower.startsWith("news ") || lower.startsWith("search ") ||
            lower.startsWith("research ") || lower.startsWith("calc ") ||
            lower.startsWith("stats ") || lower.startsWith("yaad rakho") ||
            lower.startsWith("remember ")""",
    """        return lower.startsWith("weather ") || lower.startsWith("mausam ") ||
            lower.startsWith("news ") || lower.startsWith("khabar ") ||
            lower.startsWith("latest news") || lower.startsWith("search ") ||
            lower.startsWith("google ") || lower.startsWith("research ") ||
            lower.startsWith("calc ") || lower.startsWith("stats ") ||
            lower.startsWith("yaad rakho") || lower.startsWith("remember ") ||
            lower.contains("browser se") || lower.contains("browser par") ||
            lower.contains("internet par") || lower.contains("online search") ||
            lower.contains("dhundo") || lower.contains("dhoondo") || lower.contains("khojo")""",
)
print("MYRA general-knowledge policy and Hindi/Hinglish routing patches applied.")
