from pathlib import Path

ROOT = Path("myra-source")

def patch(rel, old, new):
    p = ROOT / rel
    s = p.read_text(encoding="utf-8")
    if new in s:
        return
    n = s.count(old)
    if n != 1:
        raise SystemExit(f"{rel}: expected one exact anchor, found {n}; refusing unsafe edit")
    p.write_text(s.replace(old, new, 1), encoding="utf-8")

audio = "app/src/main/java/com/myra/assistant/ai/AudioEngine.kt"
patch(audio,
'''                MediaRecorder.AudioSource.VOICE_RECOGNITION,
                MIC_SAMPLE_RATE,''',
'''                MediaRecorder.AudioSource.VOICE_COMMUNICATION,
                MIC_SAMPLE_RATE,''')
patch(audio,
'''                AudioAttributes.Builder()
                    .setUsage(AudioAttributes.USAGE_ASSISTANT)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)''',
'''                AudioAttributes.Builder()
                    .setUsage(AudioAttributes.USAGE_VOICE_COMMUNICATION)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)''')
patch(audio,
'''        audioTrack = track
        isPlaybackRunning.set(true)''',
'''        if (track.state != AudioTrack.STATE_INITIALIZED) {
            runCatching { track.release() }
            onError?.invoke("AudioTrack could not initialize for MYRA voice output.")
            return
        }
        audioTrack = track
        isPlaybackRunning.set(true)''')

live = "app/src/main/java/com/myra/assistant/ai/GeminiLiveClient.kt"
patch(live,
'''    private val isConnecting = AtomicBoolean(false)
''',
'''    private val isConnecting = AtomicBoolean(false)
    private val loggedFirstMicPacket = AtomicBoolean(false)
    private val loggedFirstSpeakerPacket = AtomicBoolean(false)
''')
patch(live,
'''                            val pcm = Base64.decode(base64Audio, Base64.DEFAULT)
                            onAudioReceived?.invoke(pcm)''',
'''                            val pcm = Base64.decode(base64Audio, Base64.DEFAULT)
                            if (loggedFirstSpeakerPacket.compareAndSet(false, true)) {
                                onLog?.invoke("INFO", "First Gemini speaker PCM packet received (${pcm.size} bytes)")
                            }
                            onAudioReceived?.invoke(pcm)''')
patch(live,
'''        val encoded = Base64.encodeToString(pcmBytes, Base64.NO_WRAP)
        val payload = JSONObject().apply {''',
'''        val encoded = Base64.encodeToString(pcmBytes, Base64.NO_WRAP)
        if (loggedFirstMicPacket.compareAndSet(false, true)) {
            onLog?.invoke("INFO", "First microphone PCM packet sent to Gemini (${pcmBytes.size} bytes)")
        }
        val payload = JSONObject().apply {''')

print("Realtime duplex voice routing and first-packet diagnostics applied.")

# Gemini Live WebSocket uses the JSON REST field names (lower camelCase).
# Snake_case here is not accepted by the JSON WebSocket protocol and causes
# setup/input/tool messages to be ignored or rejected by the server.
live = "app/src/main/java/com/myra/assistant/ai/GeminiLiveClient.kt"
json_keys = {
    '"system_instruction"': '"systemInstruction"',
    '"generation_config"': '"generationConfig"',
    '"response_modalities"': '"responseModalities"',
    '"speech_config"': '"speechConfig"',
    '"voice_config"': '"voiceConfig"',
    '"voice_name"': '"voiceName"',
    '"prebuilt_voice_config"': '"prebuiltVoiceConfig"',
    '"function_declarations"': '"functionDeclarations"',
    '"output_audio_transcription"': '"outputAudioTranscription"',
    '"input_audio_transcription"': '"inputAudioTranscription"',
    '"realtime_input"': '"realtimeInput"',
    '"media_chunks"': '"audio"',
    '"mime_type"': '"mimeType"',
    '"client_content"': '"clientContent"',
    '"turn_complete"': '"turnComplete"',
    '"tool_response"': '"toolResponse"',
    '"function_responses"': '"functionResponses"',
}
live_path = ROOT / live
live_text = live_path.read_text(encoding="utf-8")
for old_key, new_key in json_keys.items():
    if old_key in live_text:
        live_text = live_text.replace(old_key, new_key)
live_path.write_text(live_text, encoding="utf-8")

required_wire_keys = (
    '"systemInstruction"', '"generationConfig"', '"responseModalities"',
    '"speechConfig"', '"voiceName"', '"realtimeInput"', '"audio"',
    '"mimeType"', '"clientContent"', '"turnComplete"', '"toolResponse"',
    '"functionResponses"',
)
missing = [key for key in required_wire_keys if key not in live_text]
if missing:
    raise SystemExit("Gemini Live JSON key migration incomplete: " + ", ".join(missing))

# Keep the regression test aligned with the actual Gemini Live wire schema.
test_path = ROOT / "app/src/test/java/com/myra/assistant/CompanionNetworkAndSecurityTest.kt"
test_text = test_path.read_text(encoding="utf-8")
for old_key, new_key in {
    '"generation_config"': '"generationConfig"',
    '"speech_config"': '"speechConfig"',
    '"voice_config"': '"voiceConfig"',
    '"prebuilt_voice_config"': '"prebuiltVoiceConfig"',
    '"voice_name"': '"voiceName"',
}.items():
    test_text = test_text.replace(old_key, new_key)
test_path.write_text(test_text, encoding="utf-8")

print("Gemini Live JSON wire keys migrated to camelCase; PCM input uses realtimeInput.audio.")


# Avoid transient Maven Central HTTP 429 responses in hosted CI. Google's
# read-only Maven Central mirror is queried before the canonical endpoints.
settings_path = ROOT / "settings.gradle.kts"
if settings_path.exists():
    settings_text = settings_path.read_text(encoding="utf-8")
    mirror = 'maven { url = uri("https://maven-central.storage-download.googleapis.com/maven2/") }'
    if mirror not in settings_text:
        plugin_repos_anchor = "pluginManagement {\n  repositories {"
        dependency_repos_anchor = (
            "dependencyResolutionManagement {\n"
            "  repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)\n"
            "  repositories {"
        )
        if plugin_repos_anchor not in settings_text:
            raise SystemExit("settings.gradle.kts: pluginManagement repositories block not found")
        if dependency_repos_anchor not in settings_text:
            raise SystemExit("settings.gradle.kts: dependencyResolutionManagement repositories block not found")
        settings_text = settings_text.replace(
            plugin_repos_anchor,
            plugin_repos_anchor + "\n    " + mirror,
            1,
        )
        settings_text = settings_text.replace(
            dependency_repos_anchor,
            dependency_repos_anchor + "\n    " + mirror,
            1,
        )
        settings_path.write_text(settings_text, encoding="utf-8")
    print("Google-hosted Maven Central mirror added ahead of rate-limited Maven endpoints.")
