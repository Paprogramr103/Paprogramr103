#!/usr/bin/env python3
"""Remove MYRA's user-facing Offline Wake Word mode without touching live voice audio."""
from pathlib import Path
import hashlib

ROOT = Path("myra-source")
TRIGGERS = ROOT / "app/src/main/java/com/myra/assistant/ui/screens/TriggersScreen.kt"
APP = ROOT / "app/src/main/java/com/myra/assistant/MyraApplication.kt"
AUDIO = ROOT / "app/src/main/java/com/myra/assistant/ai/AudioEngine.kt"
LIVE = ROOT / "app/src/main/java/com/myra/assistant/viewmodel/coordinators/LiveVoiceCoordinator.kt"

def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()

for p in (TRIGGERS, APP, AUDIO, LIVE):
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

if "OfflineWakeWordTriggersCard(" in TRIGGERS.read_text(encoding="utf-8"):
    raise SystemExit("::error::Offline Wake Word card remains in TriggersScreen.")
if "offlineWakeWordCoordinator.engine.setEnabledFlag(true)" in APP.read_text(encoding="utf-8"):
    raise SystemExit("::error::Offline Vosk engine can still be enabled during app startup.")
if any(sha(p) != digest for p, digest in protected_before.items()):
    raise SystemExit("::error::Protected live-voice source changed unexpectedly.")
print("PASS: Offline Wake Word UI removed; legacy setting forced off; Vosk engine startup disabled.")
print("PASS: AudioEngine.kt and LiveVoiceCoordinator.kt byte-for-byte unchanged.")
