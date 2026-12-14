#!/usr/bin/env python3
"""Remove MYRA's user-facing Offline Wake Word mode without touching live voice audio."""
from pathlib import Path
import hashlib

ROOT = Path("myra-source")
TRIGGERS = ROOT / "app/src/main/java/com/myra/assistant/ui/screens/TriggersScreen.kt"
APP = ROOT / "app/src/main/java/com/myra/assistant/MyraApplication.kt"
AUDIO = ROOT / "app/src/main/java/com/myra/assistant/ai/AudioEngine.kt"
LIVE = ROOT / "app/src/main/java/com/myra/assistant/viewmodel/coordinators/LiveVoiceCoordinator.kt"
UI_TEST = ROOT / "app/src/test/java/com/myra/assistant/Phase10OfflineWakeWordIntegrationTest.kt"

def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()

for p in (TRIGGERS, APP, AUDIO, LIVE, UI_TEST):
    if not p.is_file():
        raise SystemExit(f"::error::Required source file missing: {p}")

protected_before = {p: sha(p) for p in (AUDIO, LIVE)}

triggers = TRIGGERS.read_text(encoding="utf-8")
card_block = """        // Offline Vosk Wake Word Engine (isolated module)
        item {
            OfflineWakeWordTriggersCard(
                offlineWakeEnabled = settings.offlineWakeWordEnabled,
                offlineWakeState = offlineWakeState,
                onToggleOfflineWakeWord = onToggleOfflineWakeWord,
                onSelectLanguage = onSelectOfflineWakeLanguage,
                onDownloadModel = onDownloadOfflineWakeModel,
                onImportModelZip = onImportOfflineWakeModelZip,
                onDeleteModel = onDeleteOfflineWakeModel,
            )
        }

"""
if card_block in triggers:
    triggers = triggers.replace(card_block, "", 1)
elif "OfflineWakeWordTriggersCard(" in triggers:
    raise SystemExit("::error::Offline card exists but its exact block differs; refusing unsafe edit.")
else:
    print("TriggersScreen already has no Offline Wake Word card.")
TRIGGERS.write_text(triggers, encoding="utf-8")

app = APP.read_text(encoding="utf-8")
old = """        val initialSettings = settingsRepository.settings.value
        offlineWakeWordCoordinator.setSelectedLanguage(
            WakeWordLanguage.fromCode(initialSettings.offlineWakeWordLanguage),
        )
        offlineWakeWordCoordinator.setSensitivity(initialSettings.wakeWordSensitivity)
        if (initialSettings.offlineWakeWordEnabled && !initialSettings.wakeWordEnabled) {
            offlineWakeWordCoordinator.engine.setEnabledFlag(true)
        } else {
            if (initialSettings.offlineWakeWordEnabled && initialSettings.wakeWordEnabled) {
                settingsRepository.setOfflineWakeWordEnabled(false)
            }
            offlineWakeWordCoordinator.engine.setEnabledFlag(false)
        }
"""
new = """        val initialSettings = settingsRepository.settings.value
        offlineWakeWordCoordinator.setSelectedLanguage(
            WakeWordLanguage.fromCode(initialSettings.offlineWakeWordLanguage),
        )
        offlineWakeWordCoordinator.setSensitivity(initialSettings.wakeWordSensitivity)
        // Offline Wake Word mode is retired. Migrate old preferences off and keep
        // its AudioRecord/Vosk engine stopped so Gemini Live retains microphone access.
        settingsRepository.setOfflineWakeWordEnabled(false)
        offlineWakeWordCoordinator.engine.setEnabledFlag(false)
"""
if old in app:
    app = app.replace(old, new, 1)
elif "settingsRepository.setOfflineWakeWordEnabled(false)" in app and "offlineWakeWordCoordinator.engine.setEnabledFlag(true)" not in app:
    print("MyraApplication already forces Offline Wake Word off.")
else:
    raise SystemExit("::error::Startup activation block differs; refusing unsafe edit.")
APP.write_text(app, encoding="utf-8")

# Replace obsolete UI test with a regression assertion that the retired card is absent.
test_text = UI_TEST.read_text(encoding="utf-8")
start = "    @Test\n    fun `triggers screen displays offline wake controls missing hindi notice and confirmation dialog`() {"
next_test = "    @Test\n    fun `mutual exclusion stops legacy wake service before offline vosk and refuses start if release fails`()"
if start in test_text:
    a = test_text.index(start)
    b = test_text.index(next_test, a)
    replacement = '''    @Test
    fun `triggers screen hides retired offline wake controls`() {
        composeRule.setContent {
            MyraTheme {
                TriggersScreen(
                    uiState = MainUiState(),
                    settings = com.myra.assistant.model.MyraSettings(offlineWakeWordEnabled = true),
                    wakeWordStatusNote = "Inactive",
                    audioRouteState = AudioRouteSnapshot(),
                    onToggleWakeWord = {},
                    onToggleOverlay = {},
                    onToggleCallMonitor = {},
                    onTogglePreferBluetooth = {},
                    onToggleEdgeLighting = {},
                    onOpenBatterySettings = {},
                    onOpenDiagnostics = {},
                    onOpenConnect = {},
                    onOpenScanner = {},
                )
            }
        }
        composeRule.waitForIdle()
        assertEquals(
            0,
            composeRule.onAllNodesWithText("Offline Wake Word", substring = true)
                .fetchSemanticsNodes().size,
        )
    }

'''
    test_text = test_text[:a] + replacement + test_text[b:]
    if "assertDoesNotExist" in test_text:
        test_text = test_text.replace(
            "import androidx.compose.ui.test.assertIsDisplayed\n",
            "import androidx.compose.ui.test.assertIsDisplayed\nimport androidx.compose.ui.test.assertDoesNotExist\n",
            1,
        )
    # Compose test matchers are extension functions and must be imported explicitly.
    matcher_import = "import androidx.compose.ui.test.onAllNodesWithText\\n"
    if matcher_import.strip() not in test_text:
        package_end = test_text.find("\\n")
        if package_end < 0:
            raise SystemExit("::error::Cannot locate package declaration in UI test.")
        test_text = test_text[:package_end + 1] + "\\n" + matcher_import + test_text[package_end + 1:]
    UI_TEST.write_text(test_text, encoding="utf-8")
elif "triggers screen hides retired offline wake controls" not in test_text:
    raise SystemExit("::error::Expected obsolete Offline Wake UI test anchor not found; refusing unsafe test edit.")

if "OfflineWakeWordTriggersCard(" in TRIGGERS.read_text(encoding="utf-8"):
    raise SystemExit("::error::Offline Wake Word card remains in TriggersScreen.")
if "offlineWakeWordCoordinator.engine.setEnabledFlag(true)" in APP.read_text(encoding="utf-8"):
    raise SystemExit("::error::Offline Vosk engine can still be enabled during app startup.")
if "triggers screen displays offline wake controls" in UI_TEST.read_text(encoding="utf-8"):
    raise SystemExit("::error::Obsolete Offline Wake UI test remains.")
if any(sha(p) != digest for p, digest in protected_before.items()):
    raise SystemExit("::error::Protected live-voice source changed unexpectedly.")
print("PASS: Offline Wake Word UI removed; legacy setting forced off; Vosk engine startup disabled.")
print("PASS: UI regression test updated; internal microphone-arbitration tests retained.")
print("PASS: AudioEngine.kt and LiveVoiceCoordinator.kt byte-for-byte unchanged.")
