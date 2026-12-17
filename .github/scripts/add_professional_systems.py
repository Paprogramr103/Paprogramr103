#!/usr/bin/env python3
"""Verified task outcomes, consent-first automation, and honest personal-assistance reporting."""
from pathlib import Path
import sys
root = Path(sys.argv[1] if len(sys.argv) > 1 else "myra-source")

def patch(rel, old, new):
    p = root / rel
    s = p.read_text(encoding="utf-8")
    if new in s:
        return
    n = s.count(old)
    if n != 1:
        raise SystemExit(rel + ": expected one anchor, found " + str(n))
    p.write_text(s.replace(old, new, 1), encoding="utf-8")

(root / "app/src/main/java/com/myra/assistant/dev/VerifiedTaskExecution.kt").write_text(r'''package com.myra.assistant.dev

enum class VerifiedTaskStatus { QUEUED, RUNNING, WAITING_FOR_APPROVAL, COMPLETED, FAILED, BLOCKED, UNKNOWN }

data class VerifiedTaskResult(
    val taskId: String,
    val status: VerifiedTaskStatus,
    val result: String = "",
    val error: String? = null,
    val exitCode: Int? = null,
    val evidence: String = "",
) {
    val isSuccess: Boolean
        get() = status == VerifiedTaskStatus.COMPLETED && evidence.isNotBlank() && error.isNullOrBlank()
}

/** Consequential, private-data, and outbound actions are never silently automated. */
object AutomationPermissionPolicy {
    fun requiresUserConfirmation(isConsequential: Boolean, accessesPrivateData: Boolean, sendsExternalMessage: Boolean): Boolean =
        isConsequential || accessesPrivateData || sendsExternalMessage

    fun mayRunAutomatically(
        isConsequential: Boolean,
        accessesPrivateData: Boolean,
        sendsExternalMessage: Boolean,
        userOptedIn: Boolean,
    ): Boolean = userOptedIn && !requiresUserConfirmation(isConsequential, accessesPrivateData, sendsExternalMessage)
}
''', encoding="utf-8")

patch(
    "app/src/main/java/com/myra/assistant/dev/TermuxExecutionController.kt",
    """        val finalStage = when {
            missingExitWithoutPluginErr -> ExecutionStage.INVALID_RESULT
            missingExitWithPluginErr -> ExecutionStage.FAILED
            succeeded -> ExecutionStage.COMPLETED
            else -> ExecutionStage.FAILED
        }
""",
    """        val verifiedOutcome = VerifiedTaskResult(
            taskId = rec.id,
            status = when {
                missingExitWithoutPluginErr -> VerifiedTaskStatus.UNKNOWN
                missingExitWithPluginErr -> VerifiedTaskStatus.FAILED
                succeeded -> VerifiedTaskStatus.COMPLETED
                else -> VerifiedTaskStatus.FAILED
            },
            result = cleanOut,
            error = cleanErr.ifBlank { if (succeeded) null else "Termux command did not exit successfully." },
            exitCode = realExitCode,
            evidence = if (realExitCode != null) "Termux callback verified with execution ID and nonce." else "No exit-code evidence received.",
        )
        val finalStage = when (verifiedOutcome.status) {
            VerifiedTaskStatus.UNKNOWN -> ExecutionStage.INVALID_RESULT
            VerifiedTaskStatus.COMPLETED -> ExecutionStage.COMPLETED
            else -> ExecutionStage.FAILED
        }
""",
)

patch(
    "app/src/main/java/com/myra/assistant/dev/TermuxExecutionController.kt",
    """        // Sensitive command approval gate
        if (ready.requiresExplicitApproval && !bypassSensitiveApproval) {
""",
    """        // Consequential, private-data, and outbound actions require explicit user approval.
        val outboundAction = Regex("(?i)\\\\b(send|sms|message|whatsapp|upload|post|publish)\\\\b").containsMatchIn(cleanCmd)
        val needsUserConfirmation = ready.requiresExplicitApproval || AutomationPermissionPolicy.requiresUserConfirmation(
            // The user explicitly submitted this Termux command; require an extra gate
            // only for destructive/private-data or outbound operations. The registry's
            // SENSITIVE category is independently enforced by ready.requiresExplicitApproval.
            isConsequential = false,
            accessesPrivateData = ready.isDestructive,
            sendsExternalMessage = outboundAction,
        )
        if (needsUserConfirmation && !bypassSensitiveApproval) {
""",
)

patch(
    "app/src/main/java/com/myra/assistant/viewmodel/coordinators/AssistantBrainCoordinator.kt",
    """                steps.forEachIndexed { idx, step ->
                    val res = executePlannedStep(step.kind, step.argument, clean)
                    anyLive = anyLive || res.isLiveNetwork
                    collectedLinks.addAll(res.links)
                    stepOutputs.add("Step @@{idx + 1} [@@{step.label}]:\\n@@{res.summary}")
                }
""".replace("@@{", "$" + "{"),
    """                steps.forEachIndexed { idx, step ->
                    val res = runCatching { executePlannedStep(step.kind, step.argument, clean) }
                        .getOrElse { error ->
                            AiToolResult("Planner", "Step Failed", error.message ?: error::class.java.simpleName,
                                errorNote = error.message ?: "Unexpected execution error")
                        }
                    anyLive = anyLive || res.isLiveNetwork
                    collectedLinks.addAll(res.links)
                    val stepStatus = when {
                        res.errorNote != null -> "FAILED"
                        res.title.contains("Consent Requested", ignoreCase = true) -> "WAITING_FOR_APPROVAL"
                        res.title.contains("API Key Required", ignoreCase = true) -> "BLOCKED"
                        else -> "COMPLETED"
                    }
                    val errorLine = res.errorNote?.let { "\\nError: " + it }.orEmpty()
                    stepOutputs.add("Step " + (idx + 1) + " [" + step.label + "] — Status: " + stepStatus +
                        "\\nResult: " + res.summary + errorLine)
                }
""",
)

patch(
    "app/src/main/java/com/myra/assistant/viewmodel/coordinators/AssistantBrainCoordinator.kt",
    """        steps.forEachIndexed { idx, step ->
            val res = executePlannedStep(step.kind, step.argument, clean)
            anyLive = anyLive || res.isLiveNetwork
            collectedLinks.addAll(res.links)
            stepOutputs.add("Step @@{idx + 1} [@@{step.label}]:\\n@@{res.summary}")
        }
""".replace("@@{", "$" + "{"),
    """        steps.forEachIndexed { idx, step ->
            val res = runCatching { executePlannedStep(step.kind, step.argument, clean) }
                .getOrElse { error ->
                    AiToolResult("Planner", "Step Failed", error.message ?: error::class.java.simpleName,
                        errorNote = error.message ?: "Unexpected execution error")
                }
            anyLive = anyLive || res.isLiveNetwork
            collectedLinks.addAll(res.links)
            val stepStatus = when {
                res.errorNote != null -> "FAILED"
                res.title.contains("Consent Requested", ignoreCase = true) -> "WAITING_FOR_APPROVAL"
                res.title.contains("API Key Required", ignoreCase = true) -> "BLOCKED"
                else -> "COMPLETED"
            }
            val errorLine = res.errorNote?.let { "\\nError: " + it }.orEmpty()
            stepOutputs.add("Step " + (idx + 1) + " [" + step.label + "] — Status: " + stepStatus +
                "\\nResult: " + res.summary + errorLine)
        }
""",
)

patch(
    "app/src/main/java/com/myra/assistant/viewmodel/coordinators/AssistantBrainCoordinator.kt",
    """            val res = executePlannedStep(single.kind, single.argument, clean)
            prependToolResult(res)
            return res
""",
    """            val res = runCatching { executePlannedStep(single.kind, single.argument, clean) }
                .getOrElse { error ->
                    AiToolResult("Planner", "Step Failed", error.message ?: "Unexpected execution error",
                        errorNote = error.message ?: "Unexpected execution error")
                }
            val stepStatus = when {
                res.errorNote != null -> "FAILED"
                res.title.contains("Consent Requested", ignoreCase = true) -> "WAITING_FOR_APPROVAL"
                res.title.contains("API Key Required", ignoreCase = true) -> "BLOCKED"
                else -> "COMPLETED"
            }
            val reported = res.copy(summary = "Status: " + stepStatus + "\\nResult: " + res.summary +
                (res.errorNote?.let { "\\nError: " + it } ?: ""))
            prependToolResult(reported)
            return reported
""",
)

test = root / "app/src/test/java/com/myra/assistant/Phase24ProfessionalSystemsTest.kt"
test.parent.mkdir(parents=True, exist_ok=True)
test.write_text(r'''package com.myra.assistant

import com.myra.assistant.dev.AutomationPermissionPolicy
import com.myra.assistant.dev.VerifiedTaskResult
import com.myra.assistant.dev.VerifiedTaskStatus
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class Phase24ProfessionalSystemsTest {
    @Test fun missingEvidenceCannotBeReportedAsSuccess() {
        assertFalse(VerifiedTaskResult("x", VerifiedTaskStatus.COMPLETED).isSuccess)
        assertFalse(VerifiedTaskResult("x", VerifiedTaskStatus.UNKNOWN, exitCode = null).isSuccess)
        assertTrue(VerifiedTaskResult("x", VerifiedTaskStatus.COMPLETED, result = "done",
            exitCode = 0, evidence = "nonce-verified Termux callback").isSuccess)
    }

    @Test fun automationRequiresConsentForConsequentialPrivateOrOutboundActions() {
        assertFalse(AutomationPermissionPolicy.mayRunAutomatically(true, false, false, true))
        assertFalse(AutomationPermissionPolicy.mayRunAutomatically(false, true, false, true))
        assertFalse(AutomationPermissionPolicy.mayRunAutomatically(false, false, true, true))
        assertFalse(AutomationPermissionPolicy.mayRunAutomatically(false, false, false, false))
        assertTrue(AutomationPermissionPolicy.mayRunAutomatically(false, false, false, true))
    }
}
''', encoding="utf-8")

print("Professional systems patch applied.")
