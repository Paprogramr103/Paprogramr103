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
'''                    AudioAttributes.Builder()
                    .setUsage(AudioAttributes.USAGE_ASSISTANT)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)''',
'''                    AudioAttributes.Builder()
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
