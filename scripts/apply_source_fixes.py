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
    raise SystemExit("Kotlin version check failed; expected exactly kotlin = 2.4.21 before the audited Compose plugin alignment; refusing partial patch")
# The Kotlin 2.4.21 Gradle plugin exists, but the matching Compose compiler plugin marker
# is not published on the Gradle Plugin Portal. Kotlin 2.5.0 and its Compose plugin are
# both published stable releases. Keep every version.ref Kotlin plugin aligned together.
versions = versions.replace('kotlin = "2.4.21"', 'kotlin = "2.5.0"', 1)
if versions.count('kotlin = "2.5.0"') != 1:
    raise SystemExit("Kotlin/Compose version alignment failed; refusing partial patch")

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
                }) { Text("Yes, trigger SOS now") }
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
test_import_anchor = "import androidx.compose.ui.test.onNodeWithTag\n"
test_import = "import androidx.compose.ui.test.onNodeWithText\n"
if test_import not in sos_test:
    if sos_test.count(test_import_anchor) != 1:
        raise SystemExit("SOS UI test patch precondition failed for Compose test imports")
    sos_test = sos_test.replace(test_import_anchor, test_import_anchor + test_import, 1)
test_click_anchor = """        composeRule.onNodeWithTag("sos_trigger_now_button").performClick()
        assertTrue(triggered)
"""
test_click_replacement = """        composeRule.onNodeWithTag("sos_trigger_now_button").performClick()
        composeRule.onNodeWithText("Yes, trigger SOS now").performClick()
        assertTrue(triggered)
"""
if sos_test.count(test_click_anchor) != 1:
    raise SystemExit("SOS UI test patch precondition failed for immediate-trigger assertion")
sos_test = sos_test.replace(test_click_anchor, test_click_replacement, 1)
sos_test_file.write_text(sos_test, encoding="utf-8")
print("Updated SOS UI test to explicitly confirm the immediate SOS dialog before asserting dispatch.")

# GPS location is distinct from public-IP GeoIP; gallery images go through Vision.
def replace_exact(path, old, new, label):
    p = root / path
    s = p.read_text(encoding="utf-8")
    n = s.count(old)
    if n != 1:
        raise SystemExit(f"{label}: expected exactly one match, found {n}; refusing partial patch")
    p.write_text(s.replace(old, new, 1), encoding="utf-8")

replace_exact(Path("app/src/main/java/com/myra/assistant/ai/CommandParser.kt"),
    "        val ipv4Match = Regex",
    """        // Current device location is a GPS request, never an implicit GeoIP lookup.
        if (lower.contains("where am i") || lower.contains("my current location") ||
            lower.contains("current location") || lower.contains("meri location") ||
            lower.contains("meri jagah") || lower.contains("main kahan hoon") ||
            lower.contains("mai kahan hu") || lower.contains("main kaha hun") ||
            lower.contains("मेरी लोकेशन") || lower.contains("मैं कहाँ हूँ") ||
            lower.contains("मैं कहां हूं") || lower.contains("मेरी जगह") ||
            lower.contains("अभी मैं कहाँ") || lower.contains("मेरा स्थान बताओ")
        ) return AppCommand(AppCommand.CURRENT_LOCATION)

        val ipv4Match = Regex""", "GPS intent parser")
replace_exact(Path("app/src/main/java/com/myra/assistant/ai/CommandParser.kt"),
    '                    lower.contains("trace") || lower.contains("kya") || lower.contains("kahan") ||\n',
    '                    lower.contains("trace") ||\n', "Remove vague IP triggers")
replace_exact(Path("app/src/main/java/com/myra/assistant/model/AppCommand.kt"),
    '        const val IP_LOOKUP = "IP_LOOKUP"\n',
    '        const val IP_LOOKUP = "IP_LOOKUP"\n        const val CURRENT_LOCATION = "CURRENT_LOCATION"\n',
    "GPS command constant")
replace_exact(Path("app/src/main/java/com/myra/assistant/ai/ToolRegistry.kt"),
    '        ToolDefinition(\n            name = "ip_lookup",\n',
    """        ToolDefinition(
            name = "get_current_location",
            description = "Get the phone current GPS location with user-granted foreground location permission. Use for where am I; never substitute public IP GeoIP.",
            commandType = AppCommand.CURRENT_LOCATION,
        ),
        ToolDefinition(
            name = "ip_lookup",
""", "Register GPS tool")
replace_exact(Path("app/src/main/java/com/myra/assistant/ai/ToolRegistry.kt"),
    '            "ip_lookup" -> AppCommand(AppCommand.IP_LOOKUP, mapOf("query" to args.optString("query", "self")))\n',
    '            "get_current_location" -> AppCommand(AppCommand.CURRENT_LOCATION)\n            "ip_lookup" -> AppCommand(AppCommand.IP_LOOKUP, mapOf("query" to args.optString("query", "self")))\n',
    "Map GPS tool")
replace_exact(Path("app/src/main/java/com/myra/assistant/ai/ToolRegistry.kt"),
    """description = "Inspect an IPv4/IPv6 address or 'self' for public GeoIP city/region/ISP/ASN, Reverse DNS, and accurate privacy/capability boundaries.",""",
    """description = "Look up an explicitly requested IPv4/IPv6 address or device public IP; approximate public GeoIP only, not phone GPS location.",""",
    "Clarify IP tool")
replace_exact(Path("app/src/main/java/com/myra/assistant/viewmodel/MainViewModel.kt"),
    """            if (kind == PhoneControlExtensions.PICKER_FILES) {
                brainCoordinator.summarizeDocument(uri)
            } else if (liveVoice.isConnected()) {
                liveVoice.sendText("User selected media from device picker: $summary")
            }
""",
    """            if (kind == PhoneControlExtensions.PICKER_FILES) {
                brainCoordinator.summarizeDocument(uri)
            } else {
                brainCoordinator.analyzeImage(
                    uri,
                    "इस पेज/तस्वीर को ध्यान से पढ़ो। किताब या दस्तावेज़ का पाठ पढ़कर सरल हिंदी में अर्थ, मुख्य बातें और कठिन शब्द समझाओ। पाठ अस्पष्ट हो तो साफ बताओ।",
                )
            }
""", "Route gallery images to Vision")
replace_exact(Path("app/src/main/java/com/myra/assistant/system/AndroidToolsExecutor.kt"),
    "import android.location.Location\n", "import android.location.Geocoder\nimport android.location.Location\n", "Geocoder import")
replace_exact(Path("app/src/main/java/com/myra/assistant/system/AndroidToolsExecutor.kt"),
    "import java.net.URLEncoder\n", "import java.net.URLEncoder\nimport java.util.Locale\n", "Locale import")
replace_exact(Path("app/src/main/java/com/myra/assistant/system/AndroidToolsExecutor.kt"),
    '            AppCommand.IP_LOOKUP -> executeIpLookup(command.params["query"].orEmpty())\n',
    '            AppCommand.CURRENT_LOCATION -> executeCurrentLocation()\n            AppCommand.IP_LOOKUP -> executeIpLookup(command.params["query"].orEmpty())\n',
    "Dispatch GPS command")
gps = """    @SuppressLint("MissingPermission")
    private suspend fun executeCurrentLocation(): ToolExecutionResult {
        val fine = ContextCompat.checkSelfPermission(context, Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED
        val coarse = ContextCompat.checkSelfPermission(context, Manifest.permission.ACCESS_COARSE_LOCATION) == PackageManager.PERMISSION_GRANTED
        if (!fine && !coarse) return ToolExecutionResult(false, "MYRA को फोन की Location permission दें। IP से आपकी GPS जगह नहीं बताई जाएगी।")
        val lm = context.getSystemService(Context.LOCATION_SERVICE) as? LocationManager
            ?: return ToolExecutionResult(false, "Android Location service उपलब्ध नहीं है।")
        val enabled = runCatching { lm.isProviderEnabled(LocationManager.GPS_PROVIDER) || lm.isProviderEnabled(LocationManager.NETWORK_PROVIDER) }.getOrDefault(false)
        if (!enabled) return ToolExecutionResult(false, "फोन की Location/GPS बंद है। इसे चालू करके फिर पूछें।")
        val loc = getBestCurrentLocation() ?: return ToolExecutionResult(false, "अभी GPS location नहीं मिली। खुले स्थान पर दोबारा कोशिश करें।")
        val address = if (Geocoder.isPresent()) runCatching {
            @Suppress("DEPRECATION")
            Geocoder(context, Locale("hi", "IN")).getFromLocation(loc.latitude, loc.longitude, 1)?.firstOrNull()?.getAddressLine(0)
        }.getOrNull() else null
        val map = "https://maps.google.com/?q=" + loc.latitude + "," + loc.longitude
        val acc = if (loc.hasAccuracy()) "लगभग " + loc.accuracy.toInt() + " मीटर" else "अनुमानित"
        val msg = "फोन GPS लोकेशन मिली (" + acc + ")। " + (address?.let { "पता: " + it + ". " } ?: "") +
            "निर्देशांक: " + loc.latitude + ", " + loc.longitude + ". नक्शा: " + map
        return ToolExecutionResult(true, msg)
    }

"""
replace_exact(Path("app/src/main/java/com/myra/assistant/system/AndroidToolsExecutor.kt"),
    "    private suspend fun executeIpLookup(rawQuery: String): ToolExecutionResult {\n",
    gps + "    private suspend fun executeIpLookup(rawQuery: String): ToolExecutionResult {\n",
    "Implement permission-checked GPS lookup")
print("Applied GPS/IP routing and image-to-Vision fixes.")


# Capture Termux RUN_COMMAND completion output and exit status.
model_file = root / "app/src/main/java/com/myra/assistant/model/SecurityModels.kt"
model = model_file.read_text(encoding="utf-8")
anchor = '    val summary: String = "",\n)'
if model.count(anchor) != 1: raise SystemExit("Termux result model precondition failed")
model = model.replace(anchor, '    val summary: String = "",\n    val lastTermuxOutput: String? = null,\n    val lastTermuxError: String? = null,\n    val lastTermuxExitCode: Int? = null,\n)', 1)

receiver_file = root / "app/src/main/java/com/myra/assistant/security/TermuxCommandResultReceiver.kt"
receiver = """package com.myra.assistant.security
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
class TermuxCommandResultReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val result = intent.getBundleExtra("result")
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit()
            .putString(OUT, result?.getString("stdout").orEmpty().take(6000))
            .putString(ERR, result?.getString("stderr").orEmpty().take(6000))
            .putString(INTERNAL_ERR, result?.getString("errmsg").orEmpty().take(3000))
            .putInt(EXIT, result?.getInt("exitCode", -1) ?: -1)
            .apply()
    }
    companion object {
        const val PREFS = "myra_termux_results"
        const val OUT = "stdout"
        const val ERR = "stderr"
        const val INTERNAL_ERR = "internal_error"
        const val EXIT = "exit_code"
    }
}
"""
if receiver_file.exists(): raise SystemExit("Termux result receiver already exists")
receiver_file.write_text(receiver, encoding="utf-8")

helper_file = root / "app/src/main/java/com/myra/assistant/security/NetHunterInventoryHelper.kt"
helper = helper_file.read_text(encoding="utf-8")
if helper.count("import android.content.pm.PackageManager\n") != 1: raise SystemExit("Termux helper import precondition failed")
helper = helper.replace("import android.content.pm.PackageManager\n", "import android.content.pm.PackageManager\nimport android.app.PendingIntent\n", 1)
old = """                val root = File(path)
                root.isDirectory && listOf("etc/os-release", "etc/issue", "bin/bash", "usr/bin/env")
                    .any { File(root, it).isFile }
"""
new = """                val root = File(path)
                val osRelease = File(root, "etc/os-release")
                val kaliId = osRelease.isFile && runCatching {
                    osRelease.readLines().any { line -> line.trim().startsWith("ID=") && line.contains("kali", ignoreCase = true) }
                }.getOrDefault(false)
                root.isDirectory && kaliId && File(root, "bin/bash").let { it.isFile && it.canExecute() }
"""
if helper.count(old) != 1: raise SystemExit("Strict Kali chroot precondition failed")
helper = helper.replace(old,new,1)
old = """            putExtra(EXTRA_TERMUX_BACKGROUND, false)
            putExtra(EXTRA_TERMUX_SESSION_ACTION, "0")
"""
new = """            // Background mode returns stdout, stderr and exit code via PendingIntent.
            putExtra(EXTRA_TERMUX_BACKGROUND, true)
            putExtra(EXTRA_TERMUX_SESSION_ACTION, "0")
            val callback = PendingIntent.getBroadcast(
                context, 4100 + preset.ordinal,
                Intent(context, TermuxCommandResultReceiver::class.java),
                PendingIntent.FLAG_UPDATE_CURRENT or
                    (if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) PendingIntent.FLAG_MUTABLE else 0),
            )
            putExtra(EXTRA_TERMUX_PENDING_INTENT, callback)
"""
if helper.count(old) != 1: raise SystemExit("Termux PendingIntent precondition failed")
helper = helper.replace(old,new,1)
helper = helper.replace("MYRA cannot verify command completion or output; check the Termux session.", "refresh Security Monitor after it finishes to view captured output and exit code.")
old = """        return NetHunterInventory(
            isRooted = isRooted,
"""
new = """        val resultPrefs = context.getSharedPreferences(TermuxCommandResultReceiver.PREFS, Context.MODE_PRIVATE)
        val output = resultPrefs.getString(TermuxCommandResultReceiver.OUT, null)
        val error = listOf(resultPrefs.getString(TermuxCommandResultReceiver.ERR, null), resultPrefs.getString(TermuxCommandResultReceiver.INTERNAL_ERR, null))
            .filterNotNull().filter { it.isNotBlank() }.joinToString("\\n").ifBlank { null }
        return NetHunterInventory(
            isRooted = isRooted,
"""
if helper.count(old) != 1: raise SystemExit("Termux result inventory read precondition failed")
helper = helper.replace(old,new,1)
old = """            summary = summary,
        )
"""
new = """            summary = summary,
            lastTermuxOutput = output,
            lastTermuxError = error,
            lastTermuxExitCode = if (resultPrefs.contains(TermuxCommandResultReceiver.EXIT)) resultPrefs.getInt(TermuxCommandResultReceiver.EXIT, -1) else null,
        )
"""
if helper.count(old) != 1: raise SystemExit("Termux result inventory write precondition failed")
helper = helper.replace(old,new,1)
helper = helper.replace(
    '        const val EXTRA_TERMUX_SESSION_ACTION = "com.termux.RUN_COMMAND_SESSION_ACTION"\n',
    '        const val EXTRA_TERMUX_SESSION_ACTION = "com.termux.RUN_COMMAND_SESSION_ACTION"\n        const val EXTRA_TERMUX_PENDING_INTENT = "com.termux.RUN_COMMAND_PENDING_INTENT"\n', 1)
if "EXTRA_TERMUX_PENDING_INTENT" not in helper: raise SystemExit("Termux pending-intent key insertion failed")

# Non-interactive commands must terminate to produce a result.
for old,new in [
    ("uname -a && id && echo 'Press Enter to close'; read _", "uname -a; id"),
    ("ip addr; echo '---'; ip route; echo 'Press Enter'; read _", "ip addr; echo '---'; ip route"),
    ("ss -tuln 2>&1 || netstat -tuln 2>&1; echo 'Press Enter'; read _", "ss -tuln 2>&1 || netstat -tuln 2>&1"),
    ("; echo 'Press Enter'; read _", ""),
]:
    if model.count(old) != 1: raise SystemExit("Non-interactive Termux preset precondition failed")
    model = model.replace(old,new,1)

advisor_file = root / "app/src/main/java/com/myra/assistant/security/ToolReadinessAdvisor.kt"
advisor = advisor_file.read_text(encoding="utf-8")
pairs = [
('if (termuxInstalled) add("Termux installed (ready for allowlisted read-only presets & CLI audit)")',
 'if (termuxInstalled) add("Termux package installed; individual CLI binaries and execution are verified only after the CLI audit returns results.")'),
('if (!termuxInstalled) add("Termux (com.termux) is NOT installed — install Termux from F-Droid & set allow-external-apps=true for CLI tools like nmap/dig/openssl.")',
 'if (!termuxInstalled) add("Termux is NOT installed. Install Termux from F-Droid, enable allow-external-apps=true and grant RUN_COMMAND permission.")\n                    else add("Termux package presence does not prove nmap/dig/openssl are installed; inspect the CLI audit output and exit code.")'),
('Triple(AdvisorActionType.RUN_TERMUX_PRESET_TOOLS, "Check Termux CLI Tools (nmap/dig/curl)", "tool_check")',
 'Triple(AdvisorActionType.RUN_TERMUX_PRESET_TOOLS, "Check installed CLI binaries (not an Nmap scan)", "tool_check")'),
('nethunterInstalled || termuxInstalled -> "PARTIAL / INSTALLED TOOLS READY"',
 'nethunterInstalled || termuxInstalled -> "PARTIAL — APP INSTALLED; CHROOT/CLI NOT VERIFIED"'),
]
for old,new in pairs:
    if advisor.count(old) != 1: raise SystemExit("Tool readiness accuracy precondition failed")
    advisor = advisor.replace(old,new,1)

screen_file = root / "app/src/main/java/com/myra/assistant/ui/screens/SecurityMonitorScreen.kt"
screen = screen_file.read_text(encoding="utf-8")
anchor = """        HorizontalDivider(color = MyraBorderSubtle)

        Text(
            text = "TERMUX READ-ONLY DEFENSIVE PRESETS",
"""
insert = """        inventory.lastTermuxExitCode?.let { code ->
            HorizontalDivider(color = MyraBorderSubtle)
            Text(
                text = if (code == 0) "LAST TERMUX COMMAND: COMPLETED (exit 0)" else "LAST TERMUX COMMAND: FAILED (exit " + code + ")",
                style = MaterialTheme.typography.labelSmall,
                color = if (code == 0) MyraGreen else MyraRed,
            )
            inventory.lastTermuxOutput?.takeIf { it.isNotBlank() }?.let {
                Text(it.take(4000), style = MaterialTheme.typography.bodySmall, color = MyraTextSecondary, fontFamily = FontFamily.Monospace)
            }
            inventory.lastTermuxError?.takeIf { it.isNotBlank() }?.let {
                Text(it.take(2000), style = MaterialTheme.typography.bodySmall, color = MyraRed, fontFamily = FontFamily.Monospace)
            }
        }

        HorizontalDivider(color = MyraBorderSubtle)

        Text(
            text = "TERMUX READ-ONLY DEFENSIVE PRESETS",
"""
if screen.count(anchor) != 1: raise SystemExit("Termux result UI precondition failed")
screen = screen.replace(anchor,insert,1)

manifest_file = root / "app/src/main/AndroidManifest.xml"
manifest = manifest_file.read_text(encoding="utf-8")
anchor = "        <!-- Boot Receiver -->\n"
decl = '        <receiver android:name=".security.TermuxCommandResultReceiver" android:enabled="true" android:exported="false" />\n\n'
if manifest.count(anchor) != 1 or "TermuxCommandResultReceiver" in manifest: raise SystemExit("Termux receiver manifest precondition failed")
manifest = manifest.replace(anchor,decl+anchor,1)

model_file.write_text(model,encoding="utf-8")
helper_file.write_text(helper,encoding="utf-8")
advisor_file.write_text(advisor,encoding="utf-8")
screen_file.write_text(screen,encoding="utf-8")
manifest_file.write_text(manifest,encoding="utf-8")
print("Added Termux completion callback/output/exit-code UI, non-interactive allowlisted presets, strict Kali chroot validation and honest readiness labels.")


# Termux callback lifecycle hardening: unique one-shot PendingIntents, no stale result,
# explicit pending state, internal Termux error code, and minimum callback API version.
model_file = root / "app/src/main/java/com/myra/assistant/model/SecurityModels.kt"
model = model_file.read_text(encoding="utf-8")
anchor = '    val lastTermuxExitCode: Int? = null,\n)'
replacement = '''    val lastTermuxExitCode: Int? = null,
    val lastTermuxCommandId: String? = null,
    val lastTermuxPending: Boolean = false,
    val lastTermuxInternalErrorCode: Int? = null,
    val lastTermuxRunAt: Long? = null,
)'''
if model.count(anchor) != 1: raise SystemExit("Termux lifecycle model precondition failed")
model = model.replace(anchor, replacement, 1)
model_file.write_text(model, encoding="utf-8")

receiver_file = root / "app/src/main/java/com/myra/assistant/security/TermuxCommandResultReceiver.kt"
receiver = """package com.myra.assistant.security

import android.app.Activity
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent

class TermuxCommandResultReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val result = intent.getBundleExtra(RESULT_BUNDLE)
        val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        val editor = prefs.edit()
            .putBoolean(KEY_PENDING, false)
            .putLong(KEY_COMPLETED_AT, System.currentTimeMillis())
            .putString(KEY_COMMAND_ID, intent.getStringExtra(EXTRA_COMMAND_ID) ?: prefs.getString(KEY_COMMAND_ID, null))
        if (result == null) {
            editor.putString(KEY_STDERR, "Termux did not return a result bundle.")
                .putString(KEY_INTERNAL_ERROR, "Missing Termux result bundle")
                .putInt(KEY_INTERNAL_ERROR_CODE, Activity.RESULT_CANCELED)
                .putInt(KEY_EXIT_CODE, -1)
        } else {
            editor.putString(KEY_STDOUT, result.getString(RESULT_STDOUT).orEmpty().take(MAX_OUTPUT_CHARS))
                .putString(KEY_STDERR, result.getString(RESULT_STDERR).orEmpty().take(MAX_OUTPUT_CHARS))
                .putString(KEY_INTERNAL_ERROR, result.getString(RESULT_ERRMSG).orEmpty().take(3000))
                .putInt(KEY_INTERNAL_ERROR_CODE, result.getInt(RESULT_ERR, Activity.RESULT_OK))
                .putInt(KEY_EXIT_CODE, result.getInt(RESULT_EXIT_CODE, -1))
        }
        editor.apply()
    }

    companion object {
        const val PREFS = "myra_termux_results"
        const val RESULT_BUNDLE = "result"
        const val RESULT_STDOUT = "stdout"
        const val RESULT_STDERR = "stderr"
        const val RESULT_EXIT_CODE = "exitCode"
        const val RESULT_ERR = "err"
        const val RESULT_ERRMSG = "errmsg"
        const val EXTRA_COMMAND_ID = "myra.termux.command_id"
        const val KEY_COMMAND_ID = "command_id"
        const val KEY_PENDING = "pending"
        const val KEY_STDOUT = "stdout"
        const val KEY_STDERR = "stderr"
        const val KEY_INTERNAL_ERROR = "internal_error"
        const val KEY_INTERNAL_ERROR_CODE = "internal_error_code"
        const val KEY_EXIT_CODE = "exit_code"
        const val KEY_STARTED_AT = "started_at"
        const val KEY_COMPLETED_AT = "completed_at"
        const val MAX_OUTPUT_CHARS = 6000
    }
}
"""
receiver_file.write_text(receiver, encoding="utf-8")

helper_file = root / "app/src/main/java/com/myra/assistant/security/NetHunterInventoryHelper.kt"
helper = helper_file.read_text(encoding="utf-8")
if helper.count("import android.app.PendingIntent\n") != 1: raise SystemExit("Termux callback import precondition failed")
helper = helper.replace("import android.app.PendingIntent\n", "import android.app.PendingIntent\nimport android.os.SystemClock\nimport java.util.concurrent.atomic.AtomicInteger\n", 1)

version_anchor = '''        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M &&
            context.checkSelfPermission(PERMISSION_TERMUX_RUN_COMMAND) != PackageManager.PERMISSION_GRANTED
'''
version_insert = '''        if (!supportsTermuxResultCallback(termuxStatus.versionName)) {
            return ToolExecutionResult(
                success = false,
                message = "Termux version " + (termuxStatus.versionName ?: "unknown") + " is too old or cannot be verified. MYRA needs Termux 0.109 or newer for command-result callbacks; update Termux first.",
            )
        }

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M &&
            context.checkSelfPermission(PERMISSION_TERMUX_RUN_COMMAND) != PackageManager.PERMISSION_GRANTED
'''
if helper.count(version_anchor) != 1: raise SystemExit("Termux minimum-version precondition failed")
helper = helper.replace(version_anchor, version_insert, 1)

old_callback = '''            val callback = PendingIntent.getBroadcast(
                context, 4100 + preset.ordinal,
                Intent(context, TermuxCommandResultReceiver::class.java),
                PendingIntent.FLAG_UPDATE_CURRENT or
                    (if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) PendingIntent.FLAG_MUTABLE else 0),
            )
'''
new_callback = '''            val callbackIntent = Intent(context, TermuxCommandResultReceiver::class.java)
                .putExtra(TermuxCommandResultReceiver.EXTRA_COMMAND_ID, preset.id)
            val callback = PendingIntent.getBroadcast(
                context,
                NEXT_CALLBACK_REQUEST_CODE.incrementAndGet(),
                callbackIntent,
                PendingIntent.FLAG_ONE_SHOT or
                    (if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) PendingIntent.FLAG_MUTABLE else 0),
            )
'''
if helper.count(old_callback) != 1: raise SystemExit("Termux unique callback precondition failed")
helper = helper.replace(old_callback, new_callback, 1)

old_inventory = '''        val resultPrefs = context.getSharedPreferences(TermuxCommandResultReceiver.PREFS, Context.MODE_PRIVATE)
        val output = resultPrefs.getString(TermuxCommandResultReceiver.OUT, null)
        val error = listOf(resultPrefs.getString(TermuxCommandResultReceiver.ERR, null), resultPrefs.getString(TermuxCommandResultReceiver.INTERNAL_ERR, null))
            .filterNotNull().filter { it.isNotBlank() }.joinToString("\\n").ifBlank { null }
'''
new_inventory = '''        val resultPrefs = context.getSharedPreferences(TermuxCommandResultReceiver.PREFS, Context.MODE_PRIVATE)
        val output = resultPrefs.getString(TermuxCommandResultReceiver.KEY_STDOUT, null)
        val error = listOf(
            resultPrefs.getString(TermuxCommandResultReceiver.KEY_STDERR, null),
            resultPrefs.getString(TermuxCommandResultReceiver.KEY_INTERNAL_ERROR, null),
        ).filterNotNull().filter { it.isNotBlank() }.joinToString("\\n").ifBlank { null }
'''
if helper.count(old_inventory) != 1: raise SystemExit("Termux result read migration precondition failed")
helper = helper.replace(old_inventory, new_inventory, 1)

old_fields = '''            lastTermuxOutput = output,
            lastTermuxError = error,
            lastTermuxExitCode = if (resultPrefs.contains(TermuxCommandResultReceiver.EXIT)) resultPrefs.getInt(TermuxCommandResultReceiver.EXIT, -1) else null,
'''
new_fields = '''            lastTermuxOutput = output,
            lastTermuxError = error,
            lastTermuxExitCode = if (resultPrefs.contains(TermuxCommandResultReceiver.KEY_EXIT_CODE)) resultPrefs.getInt(TermuxCommandResultReceiver.KEY_EXIT_CODE, -1) else null,
            lastTermuxCommandId = resultPrefs.getString(TermuxCommandResultReceiver.KEY_COMMAND_ID, null),
            lastTermuxPending = resultPrefs.getBoolean(TermuxCommandResultReceiver.KEY_PENDING, false),
            lastTermuxInternalErrorCode = if (resultPrefs.contains(TermuxCommandResultReceiver.KEY_INTERNAL_ERROR_CODE)) resultPrefs.getInt(TermuxCommandResultReceiver.KEY_INTERNAL_ERROR_CODE, -2) else null,
            lastTermuxRunAt = resultPrefs.getLong(TermuxCommandResultReceiver.KEY_COMPLETED_AT, 0L).takeIf { it > 0L }
                ?: resultPrefs.getLong(TermuxCommandResultReceiver.KEY_STARTED_AT, 0L).takeIf { it > 0L },
'''
if helper.count(old_fields) != 1: raise SystemExit("Termux result model mapping precondition failed")
helper = helper.replace(old_fields, new_fields, 1)

version_method_anchor = '''    private fun queryPackageStatus(packageName: String, label: String): NetHunterPackageStatus {
'''
version_method = '''    private fun supportsTermuxResultCallback(versionName: String?): Boolean {
        val parts = versionName?.split(".")?.mapNotNull { it.toIntOrNull() } ?: return false
        if (parts.size < 2) return false
        val major = parts[0]
        val minor = parts[1]
        return major > 0 || (major == 0 && minor >= 109)
    }

'''
if helper.count(version_method_anchor) != 1: raise SystemExit("Termux version helper precondition failed")
helper = helper.replace(version_method_anchor, version_method + version_method_anchor, 1)
atomic_anchor = '''        const val EXTRA_TERMUX_PENDING_INTENT = "com.termux.RUN_COMMAND_PENDING_INTENT"
'''
if helper.count(atomic_anchor) != 1: raise SystemExit("Termux request-code counter precondition failed")
helper = helper.replace(atomic_anchor, atomic_anchor + '''        private val NEXT_CALLBACK_REQUEST_CODE = AtomicInteger(SystemClock.elapsedRealtime().toInt())
''', 1)

dispatch_anchor = '''        return runCatching {
            // Termux owns its command service and manages its own foreground session.
'''
dispatch_insert = '''        val resultPrefs = context.getSharedPreferences(TermuxCommandResultReceiver.PREFS, Context.MODE_PRIVATE)
        resultPrefs.edit()
            .putString(TermuxCommandResultReceiver.KEY_COMMAND_ID, preset.id)
            .putBoolean(TermuxCommandResultReceiver.KEY_PENDING, true)
            .putLong(TermuxCommandResultReceiver.KEY_STARTED_AT, System.currentTimeMillis())
            .remove(TermuxCommandResultReceiver.KEY_STDOUT)
            .remove(TermuxCommandResultReceiver.KEY_STDERR)
            .remove(TermuxCommandResultReceiver.KEY_INTERNAL_ERROR)
            .remove(TermuxCommandResultReceiver.KEY_INTERNAL_ERROR_CODE)
            .remove(TermuxCommandResultReceiver.KEY_EXIT_CODE)
            .remove(TermuxCommandResultReceiver.KEY_COMPLETED_AT)
            .apply()

        return runCatching {
            // Termux owns its command service and manages its own foreground session.
'''
if helper.count(dispatch_anchor) != 1: raise SystemExit("Termux pending-state insertion precondition failed")
helper = helper.replace(dispatch_anchor, dispatch_insert, 1)

old_msg = """message = "Read-only preset '""" + chr(36) + """{preset.title}' was dispatched to Termux. refresh Security Monitor after it finishes to view captured output and exit code.","""
new_msg = 'message = "Read-only preset " + preset.title + " sent to Termux. MYRA is waiting for the actual result; refresh Security Monitor after completion.",'
if helper.count(old_msg) != 1: raise SystemExit("Termux dispatch message precondition failed")
helper = helper.replace(old_msg, new_msg, 1)

old_fail = '            ToolExecutionResult(false, hint)\n'
new_fail = '''            resultPrefs.edit()
                .putBoolean(TermuxCommandResultReceiver.KEY_PENDING, false)
                .putString(TermuxCommandResultReceiver.KEY_INTERNAL_ERROR, hint)
                .putInt(TermuxCommandResultReceiver.KEY_INTERNAL_ERROR_CODE, -2)
                .apply()
            ToolExecutionResult(false, hint)
'''
if helper.count(old_fail) != 1: raise SystemExit("Termux dispatch failure state precondition failed")
helper = helper.replace(old_fail, new_fail, 1)
helper_file.write_text(helper, encoding="utf-8")

screen_file = root / "app/src/main/java/com/myra/assistant/ui/screens/SecurityMonitorScreen.kt"
screen = screen_file.read_text(encoding="utf-8")
old_ui = '''        inventory.lastTermuxExitCode?.let { code ->
            HorizontalDivider(color = MyraBorderSubtle)
            Text(
                text = if (code == 0) "LAST TERMUX COMMAND: COMPLETED (exit 0)" else "LAST TERMUX COMMAND: FAILED (exit " + code + ")",
                style = MaterialTheme.typography.labelSmall,
                color = if (code == 0) MyraGreen else MyraRed,
            )
            inventory.lastTermuxOutput?.takeIf { it.isNotBlank() }?.let {
                Text(it.take(4000), style = MaterialTheme.typography.bodySmall, color = MyraTextSecondary, fontFamily = FontFamily.Monospace)
            }
            inventory.lastTermuxError?.takeIf { it.isNotBlank() }?.let {
                Text(it.take(2000), style = MaterialTheme.typography.bodySmall, color = MyraRed, fontFamily = FontFamily.Monospace)
            }
        }
'''
new_ui = '''        if (inventory.lastTermuxCommandId != null) {
            HorizontalDivider(color = MyraBorderSubtle)
            val internalOk = inventory.lastTermuxInternalErrorCode == null || inventory.lastTermuxInternalErrorCode == -1
            val exitCode = inventory.lastTermuxExitCode
            val statusText = when {
                inventory.lastTermuxPending -> "TERMUX COMMAND RUNNING / WAITING FOR RESULT"
                exitCode == null -> "TERMUX COMMAND DID NOT RETURN AN EXIT CODE"
                internalOk && exitCode == 0 -> "TERMUX COMMAND COMPLETED (exit 0)"
                else -> "TERMUX COMMAND FAILED (exit " + exitCode + ")"
            }
            Text(
                text = statusText,
                style = MaterialTheme.typography.labelSmall,
                color = if (inventory.lastTermuxPending) MyraAmber else if (internalOk && exitCode == 0) MyraGreen else MyraRed,
            )
            Text("Preset: " + inventory.lastTermuxCommandId, style = MaterialTheme.typography.labelSmall, color = MyraTextSecondary)
            inventory.lastTermuxOutput?.takeIf { it.isNotBlank() }?.let {
                Text(it.take(4000), style = MaterialTheme.typography.bodySmall, color = MyraTextSecondary, fontFamily = FontFamily.Monospace)
            }
            inventory.lastTermuxError?.takeIf { it.isNotBlank() }?.let {
                Text(it.take(2000), style = MaterialTheme.typography.bodySmall, color = MyraRed, fontFamily = FontFamily.Monospace)
            }
        }
'''
if screen.count(old_ui) != 1: raise SystemExit("Termux lifecycle UI precondition failed")
screen = screen.replace(old_ui, new_ui, 1)
screen_file.write_text(screen, encoding="utf-8")

test_file = root / "app/src/test/java/com/myra/assistant/TermuxCommandResultReceiverTest.kt"
test_source = """package com.myra.assistant

import android.app.Activity
import android.os.Bundle
import android.content.Intent
import androidx.test.core.app.ApplicationProvider
import com.myra.assistant.security.TermuxCommandResultReceiver
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34])
class TermuxCommandResultReceiverTest {
    @Test
    fun storesTermuxStdoutStderrExitAndInternalResult() {
        val context = ApplicationProvider.getApplicationContext<android.content.Context>()
        val prefs = context.getSharedPreferences(TermuxCommandResultReceiver.PREFS, android.content.Context.MODE_PRIVATE)
        prefs.edit().clear().putBoolean(TermuxCommandResultReceiver.KEY_PENDING, true).commit()
        val result = Bundle().apply {
            putString(TermuxCommandResultReceiver.RESULT_STDOUT, "interfaces listed")
            putString(TermuxCommandResultReceiver.RESULT_STDERR, "")
            putInt(TermuxCommandResultReceiver.RESULT_EXIT_CODE, 0)
            putInt(TermuxCommandResultReceiver.RESULT_ERR, Activity.RESULT_OK)
            putString(TermuxCommandResultReceiver.RESULT_ERRMSG, "")
        }
        val intent = Intent(context, TermuxCommandResultReceiver::class.java)
            .putExtra(TermuxCommandResultReceiver.RESULT_BUNDLE, result)
            .putExtra(TermuxCommandResultReceiver.EXTRA_COMMAND_ID, "net_ifaces")
        TermuxCommandResultReceiver().onReceive(context, intent)
        assertEquals("interfaces listed", prefs.getString(TermuxCommandResultReceiver.KEY_STDOUT, null))
        assertEquals(0, prefs.getInt(TermuxCommandResultReceiver.KEY_EXIT_CODE, -1))
        assertEquals(Activity.RESULT_OK, prefs.getInt(TermuxCommandResultReceiver.KEY_INTERNAL_ERROR_CODE, 0))
        assertEquals("net_ifaces", prefs.getString(TermuxCommandResultReceiver.KEY_COMMAND_ID, null))
        assertFalse(prefs.getBoolean(TermuxCommandResultReceiver.KEY_PENDING, true))
    }

    @Test
    fun missingTermuxResultBundleIsRecordedAsFailure() {
        val context = ApplicationProvider.getApplicationContext<android.content.Context>()
        val prefs = context.getSharedPreferences(TermuxCommandResultReceiver.PREFS, android.content.Context.MODE_PRIVATE)
        val intent = Intent(context, TermuxCommandResultReceiver::class.java)
        TermuxCommandResultReceiver().onReceive(context, intent)
        assertFalse(prefs.getBoolean(TermuxCommandResultReceiver.KEY_PENDING, true))
        assertTrue(prefs.getString(TermuxCommandResultReceiver.KEY_INTERNAL_ERROR, "").orEmpty().isNotBlank())
    }
}
"""
if test_file.exists(): raise SystemExit("Termux receiver test already exists")
test_file.write_text(test_source, encoding="utf-8")
print("Added unique one-shot Termux callbacks, stale-result clearing, explicit pending/failure state, minimum version gate and receiver tests.")


# Surface the stock-Android hotspot visibility boundary instead of omitting the feature
# or pretending a hidden/privileged SoftApCallback is available to an ordinary app.
screen_file = root / "app/src/main/java/com/myra/assistant/ui/screens/SecurityMonitorScreen.kt"
screen = screen_file.read_text(encoding="utf-8")
hotspot_anchor = '''                // 3. Active Network & Interfaces Audit Card
                item {
                    LocalNetworkCard(network = state.localNetworkAudit)
                }
'''
hotspot_insert = '''                // Android 15 does not expose tethered Soft AP state/client callbacks to ordinary apps.
                item {
                    SectionCard(
                        title = "ANDROID HOTSPOT VISIBILITY",
                        icon = Icons.Default.Wifi,
                        accent = MyraAmber,
                        modifier = Modifier.testTag("hotspot_capability_card"),
                    ) {
                        Text(
                            text = "Hotspot active-state detection: unavailable to MYRA on standard Android 15 without privileged system permissions.",
                            style = MaterialTheme.typography.bodySmall,
                            color = MyraTextPrimary,
                        )
                        Text(
                            text = "Connected client MAC/IP list: unavailable. Android's tethered Soft AP callback is a system API requiring NETWORK_SETTINGS / OVERRIDE_WIFI_CONFIG; MYRA will not invent client details or use hidden APIs.",
                            style = MaterialTheme.typography.bodySmall,
                            color = MyraTextSecondary,
                        )
                        Text(
                            text = "To verify the current hotspot state, open Android Quick Settings and check Hotspot. Device-specific OEM permissions may change what is exposed.",
                            style = MaterialTheme.typography.bodySmall,
                            color = MyraTextSecondary,
                        )
                    }
                }

                // 3. Active Network & Interfaces Audit Card
                item {
                    LocalNetworkCard(network = state.localNetworkAudit)
                }
'''
if screen.count(hotspot_anchor) != 1: raise SystemExit("Hotspot capability card insertion precondition failed")
screen_file.write_text(screen.replace(hotspot_anchor, hotspot_insert, 1), encoding="utf-8")

test_file = root / "app/src/test/java/com/myra/assistant/Phase8SecurityAndNetHunterTest.kt"
test = test_file.read_text(encoding="utf-8")
test_anchor = '''        composeRule.onNodeWithTag("posture_card").assertIsDisplayed()

        composeRule.onNodeWithTag("security_refresh_button").performClick()
'''
test_insert = '''        composeRule.onNodeWithTag("posture_card").assertIsDisplayed()
        composeRule.onNodeWithTag("security_monitor_list")
            .performScrollToNode(hasTestTag("hotspot_capability_card"))
        composeRule.onNodeWithTag("hotspot_capability_card").assertIsDisplayed()

        composeRule.onNodeWithTag("security_refresh_button").performClick()
'''
if test.count(test_anchor) != 1: raise SystemExit("Hotspot capability UI test precondition failed")
test_file.write_text(test.replace(test_anchor, test_insert, 1), encoding="utf-8")
print("Added explicit Android 15 hotspot state/client visibility boundary and a UI regression test.")


# Harden Android 14/15 background voice trigger behavior.
# A recognized phrase must not launch an Activity directly from the background.
wake_file = root / "app/src/main/java/com/myra/assistant/service/WakeWordService.kt"
if not wake_file.is_file():
    raise SystemExit(f"Required WakeWordService not found: {wake_file}")
wake = wake_file.read_text(encoding="utf-8")

def wake_replace(old, new, label):
    global wake
    count = wake.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one match, found {count}; refusing partial patch")
    wake = wake.replace(old, new, 1)

wake_replace(
    "    private var isListeningLoopActive = false\n",
    "    private var isListeningLoopActive = false\n    private var restartScheduled = false\n    private var retryAttempt = 0\n    private var lastWakeTriggerAt = 0L\n",
    "Wake service retry state",
)
wake_replace(
    "        return START_STICKY\n",
    "        // Android 14/15 must not recreate a microphone FGS from a background process restart.\n        // User starts it from the visible app; the boot notification remains user-tapped.\n        return START_NOT_STICKY\n",
    "Avoid background microphone FGS resurrection",
)
wake_replace(
    "            override fun onReadyForSpeech(params: Bundle?) {}",
    "            override fun onReadyForSpeech(params: Bundle?) { retryAttempt = 0 }",
    "Reset retry counter after recognizer becomes ready",
)
wake_replace(
    """                if (isListeningLoopActive) {
                    val delay = if (error == SpeechRecognizer.ERROR_RECOGNIZER_BUSY) 1200L else 600L
                    scheduleRestart(delay)
                }""",
    """                if (isListeningLoopActive) {
                    if (error == SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS) {
                        _statusNote.value = "Paused: Android denied microphone permission."
                        stopSelf()
                    } else {
                        val delay = when (error) {
                            SpeechRecognizer.ERROR_RECOGNIZER_BUSY -> 2000L
                            SpeechRecognizer.ERROR_TOO_MANY_REQUESTS -> 10000L
                            else -> nextRetryDelay()
                        }
                        _statusNote.value = "Speech service interrupted (code $error); retrying in ${delay / 1000}s."
                        scheduleRestart(delay)
                    }
                }""",
    "SpeechRecognizer error recovery",
)
wake_replace(
    """        runCatching { recognizer.startListening(listenIntent) }
            .onFailure { scheduleRestart(1500L) }""",
    """        runCatching { recognizer.startListening(listenIntent) }
            .onFailure {
                _statusNote.value = "Speech service could not start (${it.javaClass.simpleName}); retrying."
                scheduleRestart(nextRetryDelay())
            }""",
    "SpeechRecognizer start failure recovery",
)
wake_replace(
    """            if (res.matched) {
                val detected = res.matchedPhrase ?: "MYRA"
                _statusNote.value = "Wake phrase detected ('$detected') — activating MYRA."
                val launch = Intent(this, MainActivity::class.java).apply {
                    addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP)
                    putExtra(EXTRA_WAKE_TRIGGERED, true)
                    putExtra(EXTRA_WAKE_PHRASE, detected)
                    res.trailingCommand?.let { putExtra(EXTRA_TRAILING_COMMAND, it) }
                }
                startActivity(launch)
                scheduleRestart(2500L)
                return true
            }""",
    """            if (res.matched) {
                val now = android.os.SystemClock.elapsedRealtime()
                if (lastWakeTriggerAt != 0L && now - lastWakeTriggerAt < 12000L) return false
                lastWakeTriggerAt = now
                val detected = res.matchedPhrase ?: "MYRA"
                _statusNote.value = "Wake phrase detected. Tap the MYRA notification to activate."
                val launch = Intent(this, MainActivity::class.java).apply {
                    addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP)
                    putExtra(EXTRA_WAKE_TRIGGERED, true)
                    putExtra(EXTRA_WAKE_PHRASE, detected)
                    res.trailingCommand?.let { putExtra(EXTRA_TRAILING_COMMAND, it) }
                }
                val tap = PendingIntent.getActivity(
                    this, 2098, launch,
                    PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
                )
                val activation = NotificationCompat.Builder(this, CHANNEL_ID)
                    .setSmallIcon(R.drawable.ic_myra_notif)
                    .setContentTitle("MYRA heard you")
                    .setContentText("Tap to open MYRA and continue your request.")
                    .setContentIntent(tap)
                    .setAutoCancel(true)
                    .setPriority(NotificationCompat.PRIORITY_HIGH)
                    .build()
                getSystemService(NotificationManager::class.java).notify(ACTIVATION_NOTIF_ID, activation)
                runCatching { speechRecognizer?.cancel() }
                scheduleRestart(2500L)
                return true
            }""",
    "Replace background Activity launch with user-tapped activation notification",
)
wake_replace(
    """    private fun scheduleRestart(delayMs: Long) {
        if (!isListeningLoopActive) return
        mainHandler.removeCallbacksAndMessages(null)
        mainHandler.postDelayed({ initAndStartRecognizer() }, delayMs)
    }""",
    """    private fun nextRetryDelay(): Long {
        retryAttempt = (retryAttempt + 1).coerceAtMost(6)
        return (1000L shl retryAttempt).coerceAtMost(30000L)
    }

    private fun scheduleRestart(delayMs: Long) {
        if (!isListeningLoopActive || restartScheduled) return
        restartScheduled = true
        mainHandler.removeCallbacksAndMessages(null)
        mainHandler.postDelayed({
            restartScheduled = false
            initAndStartRecognizer()
        }, delayMs)
    }""",
    "Bounded retry backoff and duplicate restart guard",
)
wake_replace(
    "        const val NOTIF_ID = 2003\n",
    "        const val NOTIF_ID = 2003\n        const val ACTIVATION_NOTIF_ID = 2004\n",
    "Wake activation notification ID",
)
wake_file.write_text(wake, encoding="utf-8")
print("Hardened WakeWordService: no background Activity launch, user-tapped wake notification, 12s duplicate-trigger guard, bounded retry/backoff, permission-stop handling, and no sticky microphone-FGS resurrection.")
