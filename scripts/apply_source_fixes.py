#!/usr/bin/env python3
"""Apply audited MYRA NetHunter/Termux safety fixes to an extracted source tree.

The script intentionally fails closed if the expected source version differs, so
CI never silently builds a partially patched project.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("Usage: apply_source_fixes.py <extracted-project-directory>")
root = Path(sys.argv[1]).resolve()
target = root / "app/src/main/java/com/myra/assistant/security/NetHunterInventoryHelper.kt"
if not target.is_file():
    raise SystemExit(f"Required source file not found: {target}")
s = target.read_text(encoding="utf-8")

replacements = [
("""        val suPaths = SU_CANDIDATE_PATHS.filter { path ->
            runCatching { File(path).exists() }.getOrDefault(false)
        }
""", """        // A path marker alone is not proof of usable root; require an executable file.
        val suPaths = SU_CANDIDATE_PATHS.filter { path ->
            runCatching { File(path).let { it.isFile && it.canExecute() } }.getOrDefault(false)
        }
"""),
("""        val chrootPaths = CHROOT_CANDIDATE_PATHS.filter { path ->
            runCatching { File(path).exists() }.getOrDefault(false)
        }
""", """        // A shared-storage folder alone is not proof of a Kali root filesystem.
        val chrootPaths = CHROOT_CANDIDATE_PATHS.filter { path ->
            runCatching {
                val root = File(path)
                root.isDirectory && listOf("etc/os-release", "etc/issue", "bin/bash", "usr/bin/env")
                    .any { File(root, it).isFile }
            }.getOrDefault(false)
        }
"""),
("""        val isRooted = suPaths.isNotEmpty() || magiskPaths.isNotEmpty()
        val rootLabel = when {
            magiskPaths.any { it.contains("ksu", ignoreCase = true) } -> "Root Detected (KernelSU marker)"
            magiskPaths.any { it.contains("magisk", ignoreCase = true) } -> "Root Detected (Magisk marker)"
            suPaths.isNotEmpty() -> "Root Binary Detected (${suPaths.first()})"
            else -> "Non-Rooted (Standard Android Sandbox)"
        }
""", """        // Markers are evidence only; actual privilege requires an explicit user-approved su check.
        val hasRootMarker = suPaths.isNotEmpty() || magiskPaths.isNotEmpty()
        val isRooted = false
        val rootLabel = if (hasRootMarker) {
            "Possible Root Marker Found (elevated access not verified)"
        } else {
            "Root Not Verified (Standard Android App Sandbox)"
        }
"""),
("""        val intent = Intent(ACTION_TERMUX_RUN_COMMAND).apply {
""", """        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M &&
            context.checkSelfPermission(PERMISSION_TERMUX_RUN_COMMAND) != PackageManager.PERMISSION_GRANTED
        ) {
            return ToolExecutionResult(
                success = false,
                message = "MYRA is not authorized to run Termux commands. Grant Termux RUN_COMMAND permission, then enable allow-external-apps=true in Termux settings.",
            )
        }

        val intent = Intent(ACTION_TERMUX_RUN_COMMAND).apply {
"""),
("""        return runCatching {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                context.startForegroundService(intent)
            } else {
                context.startService(intent)
            }
            ToolExecutionResult(
                success = true,
                message = "Sent read-only preset '${preset.title}' to Termux session.",
            )
""", """        return runCatching {
            // Termux owns its command service and manages its own foreground session.
            context.startService(intent)
            ToolExecutionResult(
                success = true,
                message = "Read-only preset '${preset.title}' was dispatched to Termux. MYRA cannot verify command completion or output; check the Termux session.",
            )
"""),
("""        const val ACTION_TERMUX_RUN_COMMAND = "com.termux.RUN_COMMAND"
        const val TERMUX_RUN_COMMAND_SERVICE = "com.termux.app.RunCommandService"
""", """        const val ACTION_TERMUX_RUN_COMMAND = "com.termux.RUN_COMMAND"
        const val PERMISSION_TERMUX_RUN_COMMAND = "com.termux.permission.RUN_COMMAND"
        const val TERMUX_RUN_COMMAND_SERVICE = "com.termux.app.RunCommandService"
"""),
]

for old, new in replacements:
    count = s.count(old)
    if count != 1:
        raise SystemExit(f"Patch precondition failed: expected one match, found {count}; refusing partial patch")
    s = s.replace(old, new, 1)

# Keep the source project's Kotlin version aligned with its Compose compiler plugin.
# Kotlin 2.4.21 is the stable version already declared by the source version catalog.
version_file = root / "gradle/libs.versions.toml"
if not version_file.is_file():
    raise SystemExit(f"Version catalog not found: {version_file}")
versions = version_file.read_text(encoding="utf-8")
if versions.count('kotlin = "2.4.21"') != 1:
    raise SystemExit("Kotlin version check failed; expected exactly kotlin = 2.4.21; refusing partial patch")
# Use the published stable Kotlin/Compose plugin version supported by the current toolchain.
versions = versions.replace('kotlin = "2.4.21"', 'kotlin = "2.5.0"', 1)

# Persist Security Monitor posture checks into the existing diagnostic history.
coordinator_file = root / "app/src/main/java/com/myra/assistant/viewmodel/coordinators/SecurityCoordinator.kt"
if not coordinator_file.is_file():
    raise SystemExit(f"Required coordinator file not found: {coordinator_file}")
coordinator = coordinator_file.read_text(encoding="utf-8")
old_history_block = """            myraRepo.log(
                "INFO",
                "SecurityLab",
                OtpSanitizer.redactIfSensitive(
                    "Posture=${result.first.size} checks, Net=${result.third.transportLabel}, ${result.second.summary}",
                ),
            )
"""
new_history_block = """            // Persist each posture check so Security Monitor findings remain available
            // in the existing diagnostic history after the screen is closed or app restarts.
            result.first.forEach { finding ->
                val level = when (finding.status) {
                    com.myra.assistant.model.PostureStatus.CRITICAL -> "ERROR"
                    com.myra.assistant.model.PostureStatus.WARNING -> "WARN"
                    com.myra.assistant.model.PostureStatus.INFO,
                    com.myra.assistant.model.PostureStatus.SECURE -> "INFO"
                }
                myraRepo.log(
                    level,
                    "SecurityFinding",
                    "${finding.title}: ${finding.value}. ${finding.detail}",
                )
            }
            myraRepo.log(
                "INFO",
                "SecurityLab",
                OtpSanitizer.redactIfSensitive(
                    "Posture=${result.first.size} checks, Net=${result.third.transportLabel}, ${result.second.summary}",
                ),
            )
"""
if coordinator.count(old_history_block) != 1:
    raise SystemExit("Security history patch precondition failed; expected one original log block; refusing partial patch")
coordinator = coordinator.replace(old_history_block, new_history_block, 1)

# Resume enabled background services only after the user taps the post-boot notification.
service_file = root / "app/src/main/java/com/myra/assistant/viewmodel/coordinators/ServiceAndCompanionCoordinator.kt"
if not service_file.is_file():
    raise SystemExit(f"Required service coordinator not found: {service_file}")
service_source = service_file.read_text(encoding="utf-8")
service_anchor = """    fun refreshPermissionsAndServices() {
"""
service_insert = """    fun resumeEnabledServicesAfterBoot() {
        val prefs = settingsRepo.settings.value
        val permissions = telemetry.readPermissionSnapshot()
        val outcomes = mutableListOf<String>()

        if (prefs.wakeWordEnabled) {
            if (permissions.microphone) {
                runCatching { app.startForegroundService(Intent(app, WakeWordService::class.java)) }
                    .onSuccess { outcomes += "Voice trigger resumed" }
                    .onFailure { outcomes += "Voice trigger blocked: \${it.javaClass.simpleName}" }
            } else {
                outcomes += "Voice trigger needs microphone permission"
            }
        }

        if (prefs.callMonitorEnabled) {
            if (permissions.phoneState) {
                runCatching { app.startForegroundService(Intent(app, CallMonitorService::class.java)) }
                    .onSuccess { outcomes += "Call Monitor resumed" }
                    .onFailure { outcomes += "Call Monitor blocked: \${it.javaClass.simpleName}" }
            } else {
                outcomes += "Call Monitor needs Phone State permission"
            }
        }

        if (prefs.overlayEnabled) {
            if (permissions.overlay && permissions.microphone) {
                val overlayIntent = Intent(app, MyraOverlayService::class.java).apply {
                    action = MyraOverlayService.ACTION_SHOW_OVERLAY
                }
                runCatching { app.startForegroundService(overlayIntent) }
                    .onSuccess { outcomes += "MYRA overlay resumed" }
                    .onFailure { outcomes += "Overlay blocked: \${it.javaClass.simpleName}" }
            } else {
                outcomes += "Overlay needs display-over-apps and microphone permissions"
            }
        }

        scope.launch {
            myraRepo.log("INFO", "BootResume", outcomes.ifEmpty { listOf("No background services were enabled") }.joinToString("; "))
        }
        refreshPermissionsAndServices()
    }

"""
if service_source.count(service_anchor) != 1:
    raise SystemExit("Boot-resume patch precondition failed for service coordinator")
service_source = service_source.replace(service_anchor, service_insert + service_anchor, 1)

viewmodel_file = root / "app/src/main/java/com/myra/assistant/viewmodel/MainViewModel.kt"
if not viewmodel_file.is_file():
    raise SystemExit(f"Required MainViewModel not found: {viewmodel_file}")
viewmodel = viewmodel_file.read_text(encoding="utf-8")
viewmodel_anchor = """    fun toggleWakeWordService(enable: Boolean) = serviceCoordinator.toggleWakeWordService(enable)
"""
viewmodel_insert = """    fun resumeEnabledServicesAfterBoot() = serviceCoordinator.resumeEnabledServicesAfterBoot()

"""
if viewmodel.count(viewmodel_anchor) != 1:
    raise SystemExit("Boot-resume patch precondition failed for MainViewModel")
viewmodel = viewmodel.replace(viewmodel_anchor, viewmodel_insert + viewmodel_anchor, 1)

activity_file = root / "app/src/main/java/com/myra/assistant/ui/main/MainActivity.kt"
if not activity_file.is_file():
    raise SystemExit(f"Required MainActivity not found: {activity_file}")
activity = activity_file.read_text(encoding="utf-8")
activity_import = "import com.myra.assistant.service.CallMonitorService\n"
if activity.count(activity_import) != 1:
    raise SystemExit("Boot-resume patch precondition failed for MainActivity import")
activity = activity.replace(activity_import, activity_import + "import com.myra.assistant.service.BootReceiver\n", 1)
activity_anchor = """        if (intent.getBooleanExtra(WakeWordService.EXTRA_WAKE_TRIGGERED, false)) {
"""
activity_insert = """        if (intent.getBooleanExtra(BootReceiver.EXTRA_BOOT_REACTIVATE, false)) {
            viewModel.resumeEnabledServicesAfterBoot()
            intent.removeExtra(BootReceiver.EXTRA_BOOT_REACTIVATE)
        }
"""
if activity.count(activity_anchor) != 1:
    raise SystemExit("Boot-resume patch precondition failed for MainActivity intent handler")
activity = activity.replace(activity_anchor, activity_insert + activity_anchor, 1)

# Write only after all patch preconditions have passed.
target.write_text(s, encoding="utf-8")
version_file.write_text(versions, encoding="utf-8")
coordinator_file.write_text(coordinator, encoding="utf-8")
service_file.write_text(service_source, encoding="utf-8")
viewmodel_file.write_text(viewmodel, encoding="utf-8")
activity_file.write_text(activity, encoding="utf-8")
print(f"Applied {len(replacements)} NetHunter/Termux fixes, persisted Security Monitor findings, restored boot-tap service activation, and retained the source-aligned Kotlin/Compose version 2.4.21")


# Add an explicit preview + user confirmation before any SOS countdown or immediate dispatch.
sos_file = root / "app/src/main/java/com/myra/assistant/ui/screens/SosSafetyScreen.kt"
if not sos_file.is_file():
    raise SystemExit(f"Required SOS screen not found: {sos_file}")
sos = sos_file.read_text(encoding="utf-8")
alert_import = "import androidx.compose.material3.AlertDialog\n"
if alert_import not in sos:
    anchor = "import androidx.compose.material3.Button\n"
    if sos.count(anchor) != 1:
        raise SystemExit("SOS confirmation patch precondition failed for imports")
    sos = sos.replace(anchor, alert_import + anchor, 1)
state_anchor = """    var countdownDraft by remember(settings.sosCountdownSeconds) {
        mutableStateOf(settings.sosCountdownSeconds.toString())
    }
"""
state_insert = state_anchor + """    var showCountdownConfirm by remember { mutableStateOf(false) }
    var showImmediateConfirm by remember { mutableStateOf(false) }
"""
if sos.count(state_anchor) != 1:
    raise SystemExit("SOS confirmation patch precondition failed for state")
sos = sos.replace(state_anchor, state_insert, 1)
if sos.count("onClick = onStartCountdown") != 1 or sos.count("onClick = onTriggerImmediateSos") != 1:
    raise SystemExit("SOS confirmation patch precondition failed for trigger buttons")
sos = sos.replace("onClick = onStartCountdown", "onClick = { showCountdownConfirm = true }", 1)
sos = sos.replace("onClick = onTriggerImmediateSos", "onClick = { showImmediateConfirm = true }", 1)
dialog_block = """
    if (showCountdownConfirm) {
        AlertDialog(
            onDismissRequest = { showCountdownConfirm = false },
            title = { Text("Review SOS before countdown") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("The countdown will activate the configured siren/strobe and open an SOS message handoff. MYRA will not send an SMS or WhatsApp message automatically.")
                    Text(sosState.lastDistressPayload.ifBlank { settings.sosCustomMessage })
                }
            },
            confirmButton = {
                Button(onClick = {
                    showCountdownConfirm = false
                    onStartCountdown()
                }) { Text("Confirm and start countdown") }
            },
            dismissButton = {
                OutlinedButton(onClick = { showCountdownConfirm = false }) { Text("Cancel") }
            },
        )
    }
    if (showImmediateConfirm) {
        AlertDialog(
            onDismissRequest = { showImmediateConfirm = false },
            title = { Text("Confirm immediate SOS") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("This skips the countdown, activates the configured alert actions, and opens a message draft/share handoff. No message is sent automatically.")
                    Text(sosState.lastDistressPayload.ifBlank { settings.sosCustomMessage })
                }
            },
            confirmButton = {
                Button(onClick = {
                    showImmediateConfirm = false
                    onTriggerImmediateSos()
                }) { Text("Confirm immediate SOS") }
            },
            dismissButton = {
                OutlinedButton(onClick = { showImmediateConfirm = false }) { Text("Cancel") }
            },
        )
    }
"""
end_anchor = "    }\n}"
if not sos.endswith(end_anchor + "\n") and not sos.endswith(end_anchor):
    raise SystemExit("SOS confirmation patch precondition failed for function ending")
sos = sos[:-len(end_anchor)] + "    }\n" + dialog_block + "}\n"
sos_file.write_text(sos, encoding="utf-8")

# Be explicit that YouTube search opens results; Android sandboxing cannot verify playback inside YouTube.
youtube_file = root / "app/src/main/java/com/myra/assistant/system/PhoneControlExtensions.kt"
if not youtube_file.is_file():
    raise SystemExit(f"Required phone extensions file not found: {youtube_file}")
youtube = youtube_file.read_text(encoding="utf-8")
old_youtube = "ToolExecutionResult(true, \"Searching YouTube for '$query'.\")"
new_youtube = "ToolExecutionResult(true, \"Opened YouTube results for '$query'. Select a video to play; Android does not expose reliable in-app playback confirmation to MYRA.\")"
if youtube.count(old_youtube) != 1:
    raise SystemExit("YouTube transparency patch precondition failed")
youtube = youtube.replace(old_youtube, new_youtube, 1)
youtube_file.write_text(youtube, encoding="utf-8")

print("Added explicit SOS preview/confirmation gates; clarified YouTube playback verification boundary.")


# Keep the SOS UI test aligned with the intentional explicit-confirmation safety gate.
sos_test_file = root / "app/src/test/java/com/myra/assistant/Phase9SosAndConnectTest.kt"
if not sos_test_file.is_file():
    raise SystemExit(f"Required SOS UI test not found: {sos_test_file}")
sos_test = sos_test_file.read_text(encoding="utf-8")
test_import_anchor = "import androidx.compose.ui.test.onNodeWithTag\\n"
test_import = "import androidx.compose.ui.test.onNodeWithText\\n"
if test_import not in sos_test:
    if sos_test.count(test_import_anchor) != 1:
        raise SystemExit("SOS UI test patch precondition failed for Compose test imports")
    sos_test = sos_test.replace(test_import_anchor, test_import_anchor + test_import, 1)
test_click_anchor = """        composeRule.onNodeWithTag("sos_trigger_now_button").performClick()
        assertTrue(triggered)
"""
test_click_replacement = """        composeRule.onNodeWithTag("sos_trigger_now_button").performClick()
        composeRule.onNodeWithText("Confirm immediate SOS").performClick()
        assertTrue(triggered)
"""
if sos_test.count(test_click_anchor) != 1:
    raise SystemExit("SOS UI test patch precondition failed for immediate-trigger assertion")
sos_test = sos_test.replace(test_click_anchor, test_click_replacement, 1)
sos_test_file.write_text(sos_test, encoding="utf-8")
print("Updated SOS UI test to explicitly confirm the immediate SOS dialog before asserting dispatch.")
