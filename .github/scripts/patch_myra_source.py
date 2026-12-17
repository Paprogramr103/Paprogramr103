#!/usr/bin/env python3
"""Apply reviewed MYRA 7 source hardening patches before CI validation."""
from pathlib import Path
import sys

root = Path(sys.argv[1] if len(sys.argv) > 1 else "myra-source")

def replace_once(path: str, old: str, new: str) -> None:
    file = root / path
    source = file.read_text(encoding="utf-8")
    if new in source:
        return
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"Patch precondition failed for {path}: expected one old block, found {count}")
    file.write_text(source.replace(old, new, 1), encoding="utf-8")

replace_once("app/src/main/java/com/myra/assistant/ai/GeminiLiveClient.kt",
"""        shouldMaintainConnection.set(true)
        reconnectAttempts = 0
        reconnectTask?.cancel(false)
        openSocket(settings)
""",
"""        // A WebSocket remains non-null while the Live setup handshake is pending. The old
        // implementation cleared isConnecting in onOpen(), so a second connect() during that
        // window could close a healthy transport and start another one (often leaving the UI
        // cycling through CONNECTING). Keep connect idempotent until that socket closes/fails.
        if (shouldMaintainConnection.get() &&
            (isConnected() || webSocket != null || isConnecting.get())
        ) {
            onLog?.invoke("INFO", "Ignored duplicate Gemini Live connect request; existing session is active or setting up.")
            return
        }

        shouldMaintainConnection.set(true)
        reconnectAttempts = 0
        reconnectTask?.cancel(false)
        reconnectTask = null
        openSocket(settings)
""")

replace_once("app/src/main/java/com/myra/assistant/ai/GeminiLiveClient.kt",
"""            if (root.has("error")) {
                val err = root.optJSONObject("error")
                val msg = redactSecrets(err?.optString("message").orEmpty().ifBlank { "Gemini API returned an error." })
                val code = err?.optInt("code", 0) ?: 0
                onLog?.invoke("ERROR", "Gemini API error ($code): $msg")
                onConnectionStateChanged?.invoke(ConnectionState.ERROR, msg)
                return
            }
""",
"""            if (root.has("error")) {
                val err = root.optJSONObject("error")
                val msg = redactSecrets(err?.optString("message").orEmpty().ifBlank { "Gemini API returned an error." })
                val code = err?.optInt("code", 0) ?: 0
                onLog?.invoke("ERROR", "Gemini API error ($code): $msg")

                // An API error frame is not a successful Live session. Previously the socket
                // and isSetupComplete flag were left untouched, so isConnected() could keep
                // returning true while the UI showed ERROR and no reconnect was scheduled.
                socketGeneration.incrementAndGet() // Ignore close callbacks from this failed socket.
                val failedSocket = webSocket
                webSocket = null
                isConnecting.set(false)
                isSetupComplete.set(false)
                cancelSessionTimers()
                failedSocket?.close(1011, "Gemini API error")

                val fatalCredentialOrRequestError = code in setOf(400, 401, 403, 404)
                if (fatalCredentialOrRequestError) {
                    shouldMaintainConnection.set(false)
                    reconnectTask?.cancel(false)
                    reconnectTask = null
                    onConnectionStateChanged?.invoke(ConnectionState.ERROR, msg)
                } else if (shouldMaintainConnection.get()) {
                    onConnectionStateChanged?.invoke(ConnectionState.RECONNECTING, msg)
                    scheduleReconnect(msg)
                } else {
                    onConnectionStateChanged?.invoke(ConnectionState.ERROR, msg)
                }
                return
            }
""")

replace_once("app/src/main/java/com/myra/assistant/data/repository/MemoryRepository.kt",
"        consentGranted: Boolean = true,",
"        consentGranted: Boolean = false,")

replace_once("app/src/main/java/com/myra/assistant/data/repository/MemoryRepository.kt",
"""    suspend fun forgetMatching(query: String): Int {
        val clean = query.trim()
        if (clean.isEmpty()) return 0
        val hits = semanticSearch(clean, limit = 5)
            .filter { it.score >= 0.35 || it.memory.title.contains(clean, ignoreCase = true) || it.memory.content.contains(clean, ignoreCase = true) }
        hits.forEach { memoryDao.deleteById(it.memory.id) }
        return hits.size
    }
""",
"""    suspend fun forgetMatching(query: String): Int {
        val clean = query.trim()
        if (clean.isEmpty()) return 0

        // Deletion must be more conservative than recall/search. The old 0.35 score could
        // delete an unrelated memory merely because it shared one common word with the query.
        val normalizedQuery = normalizeMemoryPhrase(clean)
        val queryTokens = SemanticMemoryScorer.tokenize(clean).toSet()
        if (normalizedQuery.isEmpty() && queryTokens.isEmpty()) return 0

        val hits = getActiveMemoriesOnce().filter { memory ->
            val title = normalizeMemoryPhrase(memory.title)
            val content = normalizeMemoryPhrase(memory.content)
            val keywords = normalizeMemoryPhrase(memory.keywords)
            val fullText = listOf(title, content, keywords).filter { it.isNotBlank() }.joinToString(" ")
            val exactPhraseMatch = normalizedQuery.isNotEmpty() &&
                (title.contains(normalizedQuery) || content.contains(normalizedQuery) || keywords.contains(normalizedQuery))
            val memoryTokens = SemanticMemoryScorer.tokenize(fullText).toSet()
            val matchedTokenCount = queryTokens.intersect(memoryTokens).size
            val tokenMatch = when {
                queryTokens.isEmpty() -> false
                queryTokens.size == 1 -> matchedTokenCount == 1
                else -> matchedTokenCount >= minOf(2, queryTokens.size) &&
                    SemanticMemoryScorer.similarity(clean, fullText) >= 0.55
            }
            exactPhraseMatch || tokenMatch
        }
        hits.forEach { memoryDao.deleteById(it.id) }
        return hits.size
    }

    private fun normalizeMemoryPhrase(value: String): String = value
        .lowercase()
        .replace(Regex("[^\\\\p{L}\\\\p{N}]+"), " ")
        .trim()
        .replace(Regex("\\\\s+"), " ")
""")

planner_file = root / "app/src/main/java/com/myra/assistant/ai/tools/AssistantPlanner.kt"
planner_source = planner_file.read_text(encoding="utf-8")
old_condition = '            lower.startsWith("remember ") || lower.startsWith("yaad rakho") || clause.startsWith("याद रखो") -> {'
new_condition = '            lower.startsWith("remember ") || lower.startsWith("yaad rakho") || lower.startsWith("yaad rakhna") ||'
new_condition += '\n                clause.startsWith("याद रखो") || clause.startsWith("याद रखना") -> {'
if new_condition not in planner_source:
    if old_condition not in planner_source:
        raise SystemExit("Patch precondition failed for AssistantPlanner remember condition")
    planner_lines = planner_source.splitlines()
    line_index = planner_lines.index(old_condition)
    planner_lines[line_index] = new_condition.splitlines()[0]
    planner_lines.insert(line_index + 1, new_condition.splitlines()[1])
    planner_lines[line_index + 2:line_index + 3] = [
        '                val body = clause.replace(',
        '                    Regex("""(?i)^(remember|yaad\\s+rakh(?:o|na)|याद\\s+रख(?:ो|ना))\\s*(that|ki|कि)?\\s*"""),',
        '                    "",',
        '                ).trim()',
    ]
    planner_file.write_text("\n".join(planner_lines) + "\n", encoding="utf-8")

replace_once("app/src/main/java/com/myra/assistant/ai/ToolRegistry.kt",
"""    fun toAppCommand(functionName: String, args: JSONObject): AppCommand? {
        return when (functionName) {
""",
"""    fun toAppCommand(functionName: String, args: JSONObject): AppCommand? {
        val definition = definitions.firstOrNull { it.name == functionName } ?: return null
        val missingRequired = definition.requiredParams.filter { key ->
            !args.has(key) || args.isNull(key) || (args.opt(key) is String && args.optString(key).isBlank())
        }
        if (missingRequired.isNotEmpty()) return null

        return when (functionName) {
""")

test_file = root / "app/src/test/java/com/myra/assistant/Phase21BrainHardeningTest.kt"
test_file.parent.mkdir(parents=True, exist_ok=True)
test_file.write_text(r'''package com.myra.assistant

import android.app.Application
import androidx.room.Room
import androidx.test.core.app.ApplicationProvider
import com.myra.assistant.ai.ToolRegistry
import com.myra.assistant.ai.tools.AssistantPlanner
import com.myra.assistant.ai.tools.PlannedTaskKind
import com.myra.assistant.data.db.MyraDatabase
import com.myra.assistant.data.repository.MemoryRepository
import com.myra.assistant.model.MyraMood
import kotlinx.coroutines.runBlocking
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35])
class Phase21BrainHardeningTest {

    @Test
    fun memorySaveRequiresExplicitConsentAndForgetIsConservative() = runBlocking {
        val context = ApplicationProvider.getApplicationContext<Application>()
        val db = Room.inMemoryDatabaseBuilder(context, MyraDatabase::class.java)
            .allowMainThreadQueries()
            .build()
        val repo = MemoryRepository(db.aiMemoryDao(), db.missionDao())
        try {
            val denied = repo.saveMemoryWithDedup(
                title = "Coffee preference",
                content = "I prefer black coffee every morning",
            )
            assertFalse(denied.saved)
            assertTrue(repo.getActiveMemoriesOnce().isEmpty())

            assertTrue(repo.saveMemoryWithDedup(
                "Coffee preference", "I prefer black coffee every morning", "Preference", consentGranted = true,
            ).saved)
            assertTrue(repo.saveMemoryWithDedup(
                "Coffee grinder", "I bought a manual coffee grinder", "Purchase", consentGranted = true,
            ).saved)
            assertTrue(repo.saveMemoryWithDedup(
                "Gym routine", "I exercise legs every Friday", "Fitness", consentGranted = true,
            ).saved)

            assertEquals(1, repo.forgetMatching("black coffee"))
            val remaining = repo.getActiveMemoriesOnce()
            assertEquals(2, remaining.size)
            assertTrue(remaining.any { it.title == "Coffee grinder" })
            assertTrue(remaining.any { it.title == "Gym routine" })
        } finally {
            db.close()
        }
    }

    @Test
    fun plannerRecognizesHindiHinglishRememberFormsAndPreservesEightMoods() {
        assertEquals(PlannedTaskKind.SAVE_MEMORY, AssistantPlanner.decompose("yaad rakhna ki mujhe chai pasand hai").single().kind)
        assertEquals(PlannedTaskKind.SAVE_MEMORY, AssistantPlanner.decompose("याद रखना कि मुझे चाय पसंद है").single().kind)
        assertEquals(PlannedTaskKind.SAVE_MEMORY, AssistantPlanner.decompose("याद रखो कि मुझे चाय पसंद है").single().kind)
        assertEquals(8, MyraMood.entries.size)
        assertEquals(MyraMood.STUDY_MODE, MyraMood.fromInput("padhai"))
        assertEquals(MyraMood.FOCUS_MODE, MyraMood.fromInput("focus"))
    }

    @Test
    fun toolRegistryRejectsMissingRequiredFunctionArguments() {
        assertNull(ToolRegistry.toAppCommand("make_call", JSONObject()))
        assertNull(ToolRegistry.toAppCommand("navigate_maps", JSONObject().put("destination", " ")))
        assertEquals(
            com.myra.assistant.model.AppCommand.CALL,
            ToolRegistry.toAppCommand("make_call", JSONObject().put("target", "Home"))?.type,
        )
    }
}
''', encoding="utf-8")

print("MYRA 7 hardening patch set applied.")
