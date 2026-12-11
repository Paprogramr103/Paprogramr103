#!/usr/bin/env python3
from pathlib import Path

ROOT = Path("myra-source")

def patch_file(relative, old, new):
    path = ROOT / relative
    if not path.is_file():
        raise SystemExit(f"Required MYRA source file missing: {relative}")
    source = path.read_text(encoding="utf-8")
    if new in source:
        print(f"Already patched: {relative}")
        return
    if old not in source:
        raise SystemExit(f"Expected source block not found in {relative}; refusing unsafe patch")
    path.write_text(source.replace(old, new, 1), encoding="utf-8")
    print(f"Patched: {relative}")

policy = ROOT / "app/src/main/java/com/myra/assistant/ai/MyraKnowledgePolicy.kt"
policy.parent.mkdir(parents=True, exist_ok=True)
policy.write_text(Path("myra-overrides/MyraKnowledgePolicy.kt").read_text(encoding="utf-8"), encoding="utf-8")

patch_file(
    "app/src/main/java/com/myra/assistant/ai/GeminiLiveClient.kt",
    "                Critical rules:\n",
    "                ${MyraKnowledgePolicy.SYSTEM_PROMPT}\n                Critical rules:\n",
)

patch_file(
    "app/src/main/java/com/myra/assistant/viewmodel/coordinators/AssistantBrainCoordinator.kt",
    "import com.myra.assistant.ai.tools.AssistantPlanner\n",
    "import com.myra.assistant.ai.MyraKnowledgePolicy\nimport com.myra.assistant.ai.tools.AssistantPlanner\n",
)
patch_file(
    "app/src/main/java/com/myra/assistant/viewmodel/coordinators/AssistantBrainCoordinator.kt",
    "                    val ai = geminiRest.generateText(memContext + fallback)",
    "                    val ai = geminiRest.generateText(\n                        prompt = memContext + \"User question: \" + fallback,\n                        systemHint = MyraKnowledgePolicy.SYSTEM_PROMPT,\n                    )",
)
patch_file(
    "app/src/main/java/com/myra/assistant/ai/tools/AssistantPlanner.kt",
    'lower.startsWith("search ") || lower.contains("google ") || lower.contains("web search") -> {',
    'lower.startsWith("search ") || lower.contains("google ") || lower.contains("web search") ||\n                lower.contains("browser se") || lower.contains("browser par") ||\n                lower.contains("internet par") || lower.contains("online search") ||\n                lower.contains("dhundo") || lower.contains("dhoondo") || lower.contains("khojo") -> {',
)
patch_file(
    "app/src/main/java/com/myra/assistant/ai/tools/AssistantPlanner.kt",
    'Regex("""(?i)\\b(web\\s+search|search|google|for|karo)\\b""")',
    'Regex("""(?i)\\b(web\\s+search|search|google|browser|internet|online|par|se|for|karo|dhundo|dhoondo|khojo)\\b""")',
)
patch_file(
    "app/src/main/java/com/myra/assistant/viewmodel/MainViewModel.kt",
    """return lower.startsWith("weather ") || lower.startsWith("mausam ") ||
            lower.startsWith("news ") || lower.startsWith("search ") ||
            lower.startsWith("research ") || lower.startsWith("calc ") ||
            lower.startsWith("stats ") || lower.startsWith("yaad rakho") ||
            lower.startsWith("remember ")""",
    """return lower.startsWith("weather ") || lower.startsWith("mausam ") ||
            lower.startsWith("news ") || lower.startsWith("khabar ") ||
            lower.startsWith("search ") || lower.startsWith("google ") ||
            lower.startsWith("research ") || lower.startsWith("calc ") ||
            lower.startsWith("stats ") || lower.startsWith("yaad rakho") ||
            lower.startsWith("remember ") || lower.contains("browser se") ||
            lower.contains("browser par") || lower.contains("internet par") ||
            lower.contains("online search") || lower.contains("dhundo") ||
            lower.contains("dhoondo") || lower.contains("khojo") ||
            lower.startsWith("latest news")""",
)
patch_file(
    "app/src/main/java/com/myra/assistant/viewmodel/coordinators/SecurityCoordinator.kt",
    """            AdvisorActionType.RUN_TERMUX_PRESET_TOOLS ->
                runDefensiveTermuxPreset(DefensiveCliPreset.TOOL_CHECK)
            AdvisorActionType.OPEN_PERMISSIONS -> onOpenPermissions()""",
    """            AdvisorActionType.RUN_TERMUX_PRESET_TOOLS ->
                runDefensiveTermuxPreset(DefensiveCliPreset.TOOL_CHECK)
            AdvisorActionType.OPEN_NETHUNTER_WIZARD ->
                launchNetHunterApp(NetHunterInventoryHelper.PKG_NETHUNTER, "Kali NetHunter setup")
            AdvisorActionType.OPEN_PERMISSIONS -> onOpenPermissions()""",
)
patch_file(
    "app/src/test/java/com/myra/assistant/Phase4ToolsAndMemoryTest.kt",
    """    @Test
    fun `math data and static code review compute exact results`() {""",
    """    @Test
    fun `Hindi browser search phrases route to live web search`() {
        val browser = AssistantPlanner.decompose("browser se Bharat ka latest budget dhundo").single()
        assertEquals(PlannedTaskKind.WEB_SEARCH, browser.kind)
        assertTrue(browser.argument.contains("Bharat", ignoreCase = true))

        val internet = AssistantPlanner.decompose("internet par climate change research karo").single()
        assertEquals(PlannedTaskKind.WEB_SEARCH, internet.kind)
    }

    @Test
    fun `math data and static code review compute exact results`() {""",
)
patch_file(
    "app/src/main/java/com/myra/assistant/ai/tools/AssistantPlanner.kt",
    """lower.contains("browser se") || lower.contains("browser par") ||
                lower.contains("internet par") || lower.contains("online search") ||
                lower.contains("dhundo") || lower.contains("dhoondo") || lower.contains("khojo") -> {""",
    """lower.contains("browser se") || lower.contains("browser par") ||
                lower.contains("browser me") || lower.contains("browser mein") ||
                lower.contains("internet par") || lower.contains("internet pe") ||
                lower.contains("web par") || lower.contains("web pe") ||
                lower.contains("online search") || lower.contains("dhundo") ||
                lower.contains("dhoondo") || lower.contains("khojo") -> {""",
)
patch_file(
    "app/src/main/java/com/myra/assistant/viewmodel/MainViewModel.kt",
    """            lower.startsWith("latest news")""",
    """            lower.startsWith("latest news") || lower.contains("news") ||
            lower.contains("khabar") || lower.contains("headlines") ||
            lower.contains("weather") || lower.contains("mausam") ||
            lower.contains("internet pe") || lower.contains("browser me") ||
            lower.contains("browser mein") || lower.contains("web par") ||
            lower.contains("web pe")""",
)
patch_file(
    "app/src/main/java/com/myra/assistant/data/db/MyraDaos.kt",
    """    suspend fun getLastMyraMessage(): ChatEntity?
""",
    """    suspend fun getLastMyraMessage(): ChatEntity?

    @Query("SELECT * FROM chat_messages ORDER BY timestamp DESC, id DESC LIMIT :limit")
    suspend fun getRecentMessages(limit: Int): List<ChatEntity>
""",
)
patch_file(
    "app/src/main/java/com/myra/assistant/data/repository/MyraRepository.kt",
    """    val diagnosticLogs: Flow<List<DiagnosticLogEntity>> = logDao.observeLogs()""",
    """    suspend fun getRecentChatContext(limit: Int = 12): List<ChatMessage> =
        chatDao.getRecentMessages(limit.coerceIn(1, 30)).asReversed().map {
            ChatMessage(id = it.id, text = it.text, isUser = it.isUser, timestamp = it.timestamp, source = it.source)
        }

    val diagnosticLogs: Flow<List<DiagnosticLogEntity>> = logDao.observeLogs()""",
)
patch_file(
    "app/src/main/java/com/myra/assistant/viewmodel/coordinators/AssistantBrainCoordinator.kt",
    """                if (geminiRest.isConfiguredForRest()) {
                    val ai = geminiRest.generateText(""",
    """                val recentContext = myraRepo.getRecentChatContext(limit = 12)
                    .filterNot { it.isUser && it.text.trim() == fallback.trim() }
                    .takeLast(8)
                    .joinToString("\\n") { message ->
                        (if (message.isUser) "User: " else "MYRA: ") + message.text.take(1200)
                    }
                val conversationContext = if (recentContext.isNotBlank()) {
                    "Recent conversation context (oldest first):\\n$recentContext\\n\\n"
                } else {
                    ""
                }
                if (geminiRest.isConfiguredForRest()) {
                    val ai = geminiRest.generateText(""",
)
patch_file(
    "app/src/main/java/com/myra/assistant/viewmodel/coordinators/AssistantBrainCoordinator.kt",
    """prompt = memContext + "User question: " + fallback,""",
    """prompt = conversationContext + memContext + "User question: " + fallback,""",
)
patch_file(
    "app/src/main/java/com/myra/assistant/ai/tools/AssistantPlanner.kt",
    'Regex("""(?i)\\b(weather|mausam|temperature|in|of|ka|ki|batao|check)\\b""")',
    'Regex("""(?i)\\b(weather|mausam|temperature|in|of|aaj|today|abhi|current|ka|ki|ke|batao|bataiye|check)\\b""")',
)
patch_file(
    "app/src/main/java/com/myra/assistant/ai/tools/AssistantPlanner.kt",
    'Regex("""(?i)\\b(news|khabar|headlines|latest|batao|dikhao|of|about)\\b""")',
    'Regex("""(?i)\\b(news|khabar|headlines|latest|aaj|today|ka|ki|ke|batao|bataiye|dikhao|dikhaao|top|of|about)\\b""")',
)
print("MYRA AI Brain knowledge and Hindi/Hinglish web-routing patch applied.")
