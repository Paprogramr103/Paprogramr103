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

# Kotlin 2.4.21's Compose Gradle plugin marker failed to resolve in CI.
# Pin Kotlin and the matching Compose compiler plugin to 2.5.0.
version_file = root / "gradle/libs.versions.toml"
if not version_file.is_file():
    raise SystemExit(f"Version catalog not found: {version_file}")
versions = version_file.read_text(encoding="utf-8")
old_version = 'kotlin = "2.4.21"'
if versions.count(old_version) != 1:
    raise SystemExit("Kotlin version patch precondition failed; expected exactly kotlin = 2.4.21; refusing partial patch")
versions = versions.replace(old_version, 'kotlin = "2.5.0"', 1)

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
print(f"Applied {len(replacements)} NetHunter/Termux fixes, persisted Security Monitor findings, restored boot-tap service activation, and pinned Kotlin/Compose to 2.5.0")
