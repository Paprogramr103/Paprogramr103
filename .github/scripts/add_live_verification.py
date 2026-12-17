#!/usr/bin/env python3
from pathlib import Path
import sys
root = Path(sys.argv[1] if len(sys.argv) > 1 else "myra-source")

def replace_once(path, old, new):
    p = root / path
    s = p.read_text(encoding="utf-8")
    if new in s:
        return
    if s.count(old) != 1:
        raise SystemExit(f"Patch precondition failed: {path}: found {s.count(old)} matches")
    p.write_text(s.replace(old, new, 1), encoding="utf-8")

replace_once("app/src/main/java/com/myra/assistant/ai/tools/AssistantPlanner.kt",
'''            lower.contains("news") || lower.contains("khabar") || lower.contains("headlines") || lower.contains("samachar") ||
                lower.contains("current affairs") ||
                clause.contains("खबर") || clause.contains("समाचार") || clause.contains("अखबार") ||
                clause.contains("न्यूज") || clause.contains("न्यूज़") ||
                lower.contains("duniya me") || lower.contains("duniya mein") ||
                clause.contains("दुनिया में") -> {
                val topic = clause.replace(
                    Regex("""(?i)\\b(news|khabar|headlines|latest|batao|dikhao|of|about|aaj|ka|ke|ki|current|affairs|samachar)\\b|आज|का|के|की|ताज़ा|ताजा|खबर|खबरें|समाचार|अखबार|न्यूज|न्यूज़|बताओ|दिखाओ"""),
                    " ",
                ).trim().replace(Regex("\\\\s+"), " ")
                val cleanTopic = topic.ifEmpty { "Top India" }
                PlannedStep(PlannedTaskKind.NEWS, "Fetch news: $cleanTopic", cleanTopic)
            }
''',
'''            lower.contains("news") || lower.contains("khabar") || lower.contains("headlines") ||
                lower.contains("current affairs") ||
                clause.contains("खबर") || clause.contains("समाचार") ||
                clause.contains("न्यूज") || clause.contains("न्यूज़") ||
                lower.contains("duniya me") || lower.contains("duniya mein") ||
                clause.contains("दुनिया में") -> {
                val topic = clause.replace(
                    Regex("""(?i)\\b(news|khabar|headlines|latest|batao|dikhao|of|about|aaj|ka|ke|ki|current|affairs)\\b|आज|का|के|की|ताज़ा|ताजा|खबर|खबरें|समाचार|न्यूज|न्यूज़|बताओ|दिखाओ"""),
                    " ",
                ).trim().replace(Regex("\\\\s+"), " ")
                val cleanTopic = topic.ifEmpty { "Top India" }
                PlannedStep(PlannedTaskKind.NEWS, "Fetch news: $cleanTopic", cleanTopic)
            }
''')
replace_once("app/src/main/java/com/myra/assistant/ai/tools/AssistantPlanner.kt",
'''            lower.contains("memory") || lower.contains("kya yaad") || lower.contains("recall") -> {
                val q = clause.replace(Regex("""(?i)\\b(memory|recall|kya|yaad|hai|search)\\b"""), "").trim()
                PlannedStep(PlannedTaskKind.SEARCH_MEMORY, "Search AI Memory", q)
            }
''',
'''            lower.contains("memory") || lower.contains("kya yaad") || lower.contains("recall") ||
                lower.contains("what do you remember") ||
                clause.contains("क्या याद है") || clause.contains("क्या याद रख") ||
                clause.contains("मेरे बारे में क्या") -> {
                val q = clause.replace(
                    Regex("""(?i)\\b(memory|recall|what|do|you|remember|about|kya|yaad|hai|search|mere|baare|me)\\b|मेरे|बारे|में|क्या|याद|है|रखा|रखते"""),
                    " ",
                ).replace(Regex("[^\\\\p{L}\\\\p{N}]+"), " ").trim().replace(Regex("\\\\s+"), " ")
                PlannedStep(PlannedTaskKind.SEARCH_MEMORY, "Search AI Memory", q)
            }
''')
replace_once("app/src/main/java/com/myra/assistant/viewmodel/coordinators/AssistantBrainCoordinator.kt",
'''                val hits = memoryRepo.semanticSearch(arg.ifEmpty { fallback }, limit = 5)
''',
'''                // Empty query means recall the top approved memories, not search the literal question.
                val recallQuery = arg.replace(Regex("[^\\\\p{L}\\\\p{N}]+"), " ").trim()
                val hits = memoryRepo.semanticSearch(recallQuery, limit = 5)
''')
replace_once("app/src/main/java/com/myra/assistant/ai/tools/WebSearchAndNewsTool.kt",
'''                AiToolResult(
                    "News",
                    "No Headlines",
                    "No live RSS headlines returned for '$displayLabel'. Try another topic or check internet connection.",
                )
''',
'''                AiToolResult(
                    toolName = "News",
                    title = "No Headlines — $displayLabel",
                    summary = "The live feed returned no parsed headlines. Open Google News to continue; MYRA will not invent headlines.",
                    links = listOf(AiToolLink("Open Google News — $displayLabel", "https://news.google.com/home?hl=$hl&gl=IN", source = "Google News")),
                    isLiveNetwork = false,
                )
''')
replace_once("app/src/main/java/com/myra/assistant/ai/GeminiLiveClient.kt",
'''        if (shouldMaintainConnection.get() &&
            (isConnected() || webSocket != null || isConnecting.get())
        ) {
''',
'''        if (shouldIgnoreDuplicateConnect(
                shouldMaintain = shouldMaintainConnection.get(),
                connected = isConnected(),
                socketPresent = webSocket != null,
                connecting = isConnecting.get(),
            )
        ) {
''')
replace_once("app/src/main/java/com/myra/assistant/ai/GeminiLiveClient.kt",
'''        fun buildSystemPrompt(settings: MyraSettings, contextHint: String = ""): String {
''',
'''        internal fun shouldIgnoreDuplicateConnect(
            shouldMaintain: Boolean,
            connected: Boolean,
            socketPresent: Boolean,
            connecting: Boolean,
        ): Boolean = shouldMaintain && (connected || socketPresent || connecting)

        internal fun buildSpeechConfig(settings: MyraSettings): JSONObject =
            JSONObject().put(
                "voice_config",
                JSONObject().put(
                    "prebuilt_voice_config",
                    JSONObject().put("voice_name", settings.voice.voiceId),
                ),
            )

        fun buildSystemPrompt(settings: MyraSettings, contextHint: String = ""): String {
''')
replace_once("app/src/main/java/com/myra/assistant/ai/GeminiLiveClient.kt",
'''                            put(
                                "speech_config",
                                JSONObject().apply {
                                    put(
                                        "voice_config",
                                        JSONObject().apply {
                                            put(
                                                "prebuilt_voice_config",
                                                JSONObject().apply {
                                                    put("voice_name", settings.voice.voiceId)
                                                },
                                            )
                                        },
                                    )
                                },
                            )
''',
'''                            put("speech_config", buildSpeechConfig(settings))
''')

t = root / "app/src/test/java/com/myra/assistant/Phase23LiveSystemsVerificationTest.kt"
t.parent.mkdir(parents=True, exist_ok=True)
t.write_text(r'''package com.myra.assistant

import android.app.Application
import androidx.test.core.app.ApplicationProvider
import com.myra.assistant.ai.GeminiLiveClient
import com.myra.assistant.ai.tools.AssistantPlanner
import com.myra.assistant.ai.tools.GeminiRestClient
import com.myra.assistant.ai.tools.PlannedTaskKind
import com.myra.assistant.ai.tools.WebSearchAndNewsTool
import com.myra.assistant.data.preferences.SecureSettingsRepository
import com.myra.assistant.dev.ExecutionStage
import com.myra.assistant.dev.TermuxCallbackPayload
import com.myra.assistant.dev.TermuxDevBridge
import com.myra.assistant.dev.TermuxExecutionCallbackBus
import com.myra.assistant.dev.TermuxExecutionController
import com.myra.assistant.dev.TermuxExecutionStore
import com.myra.assistant.model.MyraSettings
import com.myra.assistant.model.VoiceOption
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.runBlocking
import okhttp3.OkHttpClient
import okhttp3.Protocol
import okhttp3.Response
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.ResponseBody.Companion.toResponseBody
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35])
class Phase23LiveSystemsVerificationTest {
    @Test fun hindiNewsAndMemoryRecallAreRoutedCorrectly() {
        val news = AssistantPlanner.decompose("आज का न्यूज बताओ").single()
        assertEquals(PlannedTaskKind.NEWS, news.kind)
        assertEquals("Top India", news.argument)
        val recall = AssistantPlanner.decompose("मेरे बारे में क्या याद है?").single()
        assertEquals(PlannedTaskKind.SEARCH_MEMORY, recall.kind)
        assertEquals("", recall.argument)
        val english = AssistantPlanner.decompose("what do you remember about me?").single()
        assertEquals(PlannedTaskKind.SEARCH_MEMORY, english.kind)
        assertEquals("", english.argument)
    }

    @Test fun newsReturnsVerifiedPublisherLinksAndClickableFallback() = runBlocking {
        val app = ApplicationProvider.getApplicationContext<Application>()
        val settings = SecureSettingsRepository(app)
        val rss = """<?xml version="1.0"?><rss><channel><item><title>Verified sample headline</title><link>https://publisher.example/news/123</link><pubDate>Wed, 17 Dec 2026 08:00:00 GMT</pubDate><source>Example News</source></item></channel></rss>"""
        fun client(body: String) = OkHttpClient.Builder().addInterceptor { chain ->
            Response.Builder().request(chain.request()).protocol(Protocol.HTTP_1_1).code(200)
                .message("OK").body(body.toResponseBody("application/rss+xml".toMediaType())).build()
        }.build()
        val live = WebSearchAndNewsTool(GeminiRestClient(settings), client(rss)).fetchNews("Top India", true)
        assertTrue(live.isLiveNetwork)
        assertEquals("Verified sample headline", live.links.single().title)
        assertEquals("https://publisher.example/news/123", live.links.single().url)
        val empty = WebSearchAndNewsTool(GeminiRestClient(settings), client("<rss><channel/></rss>")).fetchNews("Top India", true)
        assertFalse(empty.isLiveNetwork)
        assertTrue(empty.links.any { it.url.startsWith("https://news.google.com/") })
    }

    @Test fun aoedeVoiceConfigAndDuplicateConnectGuardAreVerified() {
        val settings = MyraSettings()
        assertEquals(VoiceOption.AOEDE, settings.voice)
        val name = GeminiLiveClient.buildSpeechConfig(settings).getJSONObject("voice_config")
            .getJSONObject("prebuilt_voice_config").getString("voice_name")
        assertEquals("Aoede", name)
        assertTrue(GeminiLiveClient.shouldIgnoreDuplicateConnect(true, false, true, false))
        assertTrue(GeminiLiveClient.shouldIgnoreDuplicateConnect(true, false, false, true))
        assertTrue(GeminiLiveClient.shouldIgnoreDuplicateConnect(true, true, false, false))
        assertFalse(GeminiLiveClient.shouldIgnoreDuplicateConnect(false, false, true, false))
        assertFalse(GeminiLiveClient.shouldIgnoreDuplicateConnect(true, false, false, false))
    }

    @Test fun termuxStdoutStderrAndExitCodeAreNeverInvented() {
        val app = ApplicationProvider.getApplicationContext<Application>()
        fun run(exit: Int?, out: String, err: String): com.myra.assistant.dev.TermuxExecRecord {
            TermuxExecutionCallbackBus.unregister()
            TermuxExecutionCallbackBus.clearInMemoryPendingForTests()
            TermuxExecutionStore.clearAll(app)
            val scope = CoroutineScope(SupervisorJob() + Dispatchers.Unconfined)
            lateinit var controller: TermuxExecutionController
            controller = TermuxExecutionController(TermuxDevBridge(app), scope, intentDispatcher = {
                val running = controller.state.value.executions.first()
                TermuxExecutionCallbackBus.dispatch(
                    TermuxCallbackPayload(running.id, running.callbackNonce, out, err, exit), context = app,
                )
                Result.success("Dispatched")
            }, timeoutOverrideMs = 10000L)
            return try {
                val submitted = controller.submitCommand("echo MYRA_TEST", optInEnabled = true)
                controller.state.value.executions.first { it.id == submitted.id }
            } finally {
                controller.release(); scope.cancel()
                TermuxExecutionCallbackBus.unregister()
                TermuxExecutionCallbackBus.clearInMemoryPendingForTests()
                TermuxExecutionStore.clearAll(app)
            }
        }
        val ok = run(0, "real stdout", "")
        assertEquals(ExecutionStage.COMPLETED, ok.stage); assertEquals(0, ok.exitCode)
        assertEquals("real stdout", ok.stdout)
        val fail = run(7, "partial output", "real stderr")
        assertEquals(ExecutionStage.FAILED, fail.stage); assertEquals(7, fail.exitCode)
        assertEquals("real stderr", fail.stderr)
        val missing = run(null, "partial output", "exit absent")
        assertEquals(ExecutionStage.INVALID_RESULT, missing.stage); assertNull(missing.exitCode)
        assertEquals("partial output", missing.stdout)
    }
}
''', encoding="utf-8")

replace_once("app/src/test/java/com/myra/assistant/Phase9cSettingsAndDiagnosticsUiTest.kt",
'''import com.myra.assistant.model.MyraSettings
''',
'''import com.myra.assistant.model.MyraSettings
import com.myra.assistant.model.MyraMood
''')
replace_once("app/src/test/java/com/myra/assistant/Phase9cSettingsAndDiagnosticsUiTest.kt",
'''        // Top section visible, personality radio options start collapsed
        composeRule.onNodeWithTag("settings_section_identity").assertIsDisplayed()
        composeRule.onNodeWithTag("personality_professional").assertDoesNotExist()

        // Scroll to Personality accordion header, expand it, select Professional Mode
        composeRule.onNodeWithTag("settings_list")
            .performScrollToNode(hasTestTag("settings_section_personality"))
        composeRule.onNodeWithTag("settings_section_personality").assertIsDisplayed().performClick()
        composeRule.waitForIdle()

        composeRule.onNodeWithTag("settings_list")
            .performScrollToNode(hasTestTag("personality_professional"))
        composeRule.onNodeWithTag("personality_professional").assertIsDisplayed().performClick()
        composeRule.waitForIdle()
''',
'''        // Eight Mood choices are the only user-facing behavior modes.
        composeRule.onNodeWithTag("settings_section_identity").assertIsDisplayed()
        composeRule.onNodeWithTag("personality_professional").assertDoesNotExist()
        composeRule.onNodeWithTag("settings_list")
            .performScrollToNode(hasTestTag("settings_section_mood"))
        composeRule.onNodeWithTag("settings_section_mood").assertIsDisplayed().performClick()
        composeRule.waitForIdle()
        composeRule.onNodeWithTag("settings_list")
            .performScrollToNode(hasTestTag("settings_mood_professional"))
        composeRule.onNodeWithTag("settings_mood_professional").assertIsDisplayed().performClick()
        composeRule.waitForIdle()
''')
replace_once("app/src/test/java/com/myra/assistant/Phase9cSettingsAndDiagnosticsUiTest.kt",
'''                    onQuickCommand = { triggeredCommands.add(it.type) },
''',
'''                    onQuickCommand = { triggeredCommands.add(it.type) },
                    onSelectMood = { savedMood = it },
''')
replace_once("app/src/test/java/com/myra/assistant/Phase9cSettingsAndDiagnosticsUiTest.kt",
'''        assertEquals(PersonalityMode.PROFESSIONAL, savedPersonality)
''',
'''        assertEquals(MyraMood.PROFESSIONAL, savedMood)
        assertEquals(PersonalityMode.GF, savedPersonality) // legacy preference remains unchanged
''')

replace_once("app/src/test/java/com/myra/assistant/Phase9cSettingsAndDiagnosticsUiTest.kt",
'''        var savedPersonality: PersonalityMode? = null
''',
'''        var savedPersonality: PersonalityMode? = null
        var savedMood: MyraMood? = null
''')

print("Live verification patch applied.")
