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

controller_file = root / "app/src/main/java/com/myra/assistant/dev/TermuxExecutionController.kt"
controller_source = controller_file.read_text(encoding="utf-8")
if "// Publish RUNNING before dispatch" not in controller_source:
    start = controller_source.index("    private fun startExecutionNow(item: QueuedExecution): TermuxExecRecord {")
    end = controller_source.index("    private fun launchWatchdog(", start)
    replacement = """    private fun startExecutionNow(item: QueuedExecution): TermuxExecRecord {
        val ready = item.readyPlan
        val current = findRecord(item.executionId) ?: TermuxExecRecord(
            id = item.executionId,
            timestampMs = clockMs(),
            command = item.rawCommand,
            purpose = ready.purpose,
            workingDir = ready.workingDir,
            category = ready.category,
            status = "Starting",
            dispatched = false,
        )

        val envNow = _state.value.envStatus
        if (ready.mode == TermuxExecutionMode.VISIBLE_TERMUX) {
            appendLine(
                item.executionId,
                TerminalLineKind.INFO,
                "Visible Termux Mode: dispatching to Termux RunCommandService requesting a foreground session (EXTRA_BACKGROUND=false, SESSION_ACTION=0). MYRA cannot verify whether the command is visibly rendered inside Termux's PTY.",
            )
        }

        // Publish RUNNING before dispatch: a very short Termux command can return its
        // PendingIntent callback before startService() returns to this method.
        val startedAt = clockMs()
        executionStartClock[item.executionId] = startedAt
        val watchdogMs = timeoutOverrideMs ?: ready.timeoutMs
        executionTimeouts[item.executionId] = watchdogMs
        val runningNote = when (ready.mode) {
            TermuxExecutionMode.MYRA_TERMINAL -> "Running via Termux RunCommandService; awaiting callback output..."
            TermuxExecutionMode.BACKGROUND_MODE -> "Running silently in Termux background; awaiting callback output..."
            TermuxExecutionMode.VISIBLE_TERMUX -> "Dispatched to RunCommandService (foreground session requested; PTY visibility unverified); awaiting callback..."
        }
        val runningRec = current.copy(
            stage = ExecutionStage.RUNNING,
            status = if (ready.mode == TermuxExecutionMode.VISIBLE_TERMUX) {
                "Dispatched to RunCommandService (foreground requested; PTY visibility unverified)"
            } else {
                "Running in " + ready.mode.displayName
            },
            dispatched = true,
            progressNote = runningNote,
        )
        upsertRecord(runningRec)
        appendLine(item.executionId, TerminalLineKind.STAGE, "[" + item.executionId + "] Stage: RUNNING (" + runningNote + ")")
        val narrationStart = if (ready.mode == TermuxExecutionMode.VISIBLE_TERMUX) {
            "Dispatched '" + item.rawCommand + "' to Termux RunCommandService requesting a foreground session (live PTY visibility inside Termux is unverified)."
        } else {
            "Running '" + item.rawCommand + "'..."
        }
        appendNarration(narrationStart, ExecutionStage.RUNNING)

        val dispatchResult = runCatching { intentDispatcher(ready.intent) }.getOrElse { Result.failure(it) }
        if (dispatchResult.isFailure) {
            // If a callback already completed the record, never overwrite that terminal result.
            val latest = findRecord(item.executionId)
            if (latest?.stage?.isTerminal == true) return latest

            executionNonces.remove(item.executionId)
            executionChains.remove(item.executionId)
            executionTimeouts.remove(item.executionId)
            executionStartClock.remove(item.executionId)
            activeWatchdogs.remove(item.executionId)?.cancel()
            val cause = dispatchResult.exceptionOrNull()
            val errMsg = when {
                !envNow.termuxInstalled && cause is SecurityException ->
                    "RUN_COMMAND permission denied or Termux not installed: " + cause.message
                cause is SecurityException ->
                    "Android denied Termux RUN_COMMAND permission: " + cause.message + ". Grant com.termux.permission.RUN_COMMAND in Android App Settings."
                else ->
                    "Failed to dispatch command to Termux RunCommandService: " + (cause?.message ?: "Unknown IPC error")
            }
            val failed = (latest ?: runningRec).copy(
                stage = ExecutionStage.FAILED,
                status = errMsg,
                dispatched = false,
                errorDetails = errMsg,
                progressNote = "Dispatch failed",
                finalSummary = errMsg,
            )
            finishAndPump(item.executionId, failed)
            appendLine(item.executionId, TerminalLineKind.ERROR, errMsg)
            appendNarration(errMsg, ExecutionStage.FAILED)
            return failed
        }

        // A fast callback may have completed the record synchronously during dispatch.
        val latest = findRecord(item.executionId)
        if (latest?.stage?.isTerminal == true) return latest
        launchWatchdog(item.executionId, delayMs = watchdogMs, totalBudgetMs = watchdogMs)
        return latest ?: runningRec
    }

"""
    controller_file.write_text(
        controller_source[:start] + replacement + controller_source[end:],
        encoding="utf-8",
    )

main_vm_file = root / "app/src/main/java/com/myra/assistant/viewmodel/MainViewModel.kt"
main_vm_source = main_vm_file.read_text(encoding="utf-8")
old_prefixes = '            "solve ", "yaad rakho", "remember ", "recall ",'
new_prefixes = '            "solve ", "yaad rakho", "yaad rakhna", "याद रखो", "याद रखना", "forget ", "bhool jao", "remember ", "recall ",'
if new_prefixes not in main_vm_source:
    if old_prefixes not in main_vm_source:
        raise SystemExit("Patch precondition failed for MainViewModel explicit brain prefixes")
    main_vm_source = main_vm_source.replace(old_prefixes, new_prefixes, 1)
old_hindi = '            cleaned.contains("याद रखो") ||'
new_hindi = '            cleaned.contains("याद रखो") ||\n            cleaned.contains("याद रखना") ||\n            cleaned.contains("भूल जाओ") ||'
if new_hindi not in main_vm_source:
    if old_hindi not in main_vm_source:
        raise SystemExit("Patch precondition failed for MainViewModel Hindi memory route")
    main_vm_source = main_vm_source.replace(old_hindi, new_hindi, 1)
main_vm_file.write_text(main_vm_source, encoding="utf-8")

replace_once("app/src/test/java/com/myra/assistant/Phase20TermuxDualTerminalTest.kt",
"""            val mapped = ToolRegistry.toAppCommand(def.name, JSONObject())
""",
"""            val args = JSONObject()
            def.requiredParams.forEach { key ->
                args.put(key, if (def.parameters[key]?.first == "BOOLEAN") true else "test")
            }
            val mapped = ToolRegistry.toAppCommand(def.name, args)
""")

replace_once("app/src/test/java/com/myra/assistant/Phase19FinalMasterVerificationTest.kt",
"""            val mapped = ToolRegistry.toAppCommand(def.name, JSONObject())
""",
"""            val args = JSONObject()
            def.requiredParams.forEach { key ->
                args.put(key, if (def.parameters[key]?.first == "BOOLEAN") true else "test")
            }
            val mapped = ToolRegistry.toAppCommand(def.name, args)
""")

termux_test_file = root / "app/src/test/java/com/myra/assistant/Phase21TermuxCallbackRaceTest.kt"
termux_test_file.parent.mkdir(parents=True, exist_ok=True)
termux_test_file.write_text(r'''package com.myra.assistant

import android.app.Application
import androidx.test.core.app.ApplicationProvider
import com.myra.assistant.dev.ExecutionStage
import com.myra.assistant.dev.TermuxCallbackPayload
import com.myra.assistant.dev.TermuxDevBridge
import com.myra.assistant.dev.TermuxExecutionCallbackBus
import com.myra.assistant.dev.TermuxExecutionController
import com.myra.assistant.dev.TermuxExecutionStore
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import org.junit.Assert.assertEquals
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35])
class Phase21TermuxCallbackRaceTest {

    @Test
    fun fastTermuxCallbackIsNotOverwrittenByLateRunningState() {
        val app = ApplicationProvider.getApplicationContext<Application>()
        TermuxExecutionCallbackBus.unregister()
        TermuxExecutionCallbackBus.clearInMemoryPendingForTests()
        TermuxExecutionStore.clearAll(app)
        val scope = CoroutineScope(SupervisorJob() + Dispatchers.Unconfined)
        lateinit var controller: TermuxExecutionController
        controller = TermuxExecutionController(
            termuxBridge = TermuxDevBridge(app),
            scope = scope,
            intentDispatcher = {
                // Simulate Termux returning immediately, before its IPC call returns to MYRA.
                val running = controller.state.value.executions.first()
                TermuxExecutionCallbackBus.dispatch(
                    TermuxCallbackPayload(
                        executionId = running.id,
                        nonce = running.callbackNonce,
                        stdout = "instant result",
                        stderr = "",
                        exitCode = 0,
                    ),
                    context = app,
                )
                Result.success("Dispatched")
            },
            timeoutOverrideMs = 10_000L,
        )

        try {
            val submitted = controller.submitCommand(
                rawCommand = "python3 --version",
                optInEnabled = true,
            )
            val finalRecord = controller.state.value.executions.first { it.id == submitted.id }
            assertEquals(ExecutionStage.COMPLETED, finalRecord.stage)
            assertEquals(0, finalRecord.exitCode)
            assertEquals("instant result", finalRecord.stdout)
        } finally {
            controller.release()
            scope.cancel()
            TermuxExecutionCallbackBus.unregister()
            TermuxExecutionCallbackBus.clearInMemoryPendingForTests()
            TermuxExecutionStore.clearAll(app)
        }
    }
}
''', encoding="utf-8")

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
