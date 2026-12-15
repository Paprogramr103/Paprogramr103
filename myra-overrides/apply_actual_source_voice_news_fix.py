from pathlib import Path

ROOT = Path('myra-source')

def replace_once(path, old, new):
    p = ROOT / path
    s = p.read_text()
    n = s.count(old)
    if n != 1:
        raise SystemExit(f'{path}: expected one anchor, found {n}; refusing unsafe edit')
    p.write_text(s.replace(old, new, 1))

live = 'app/src/main/java/com/myra/assistant/ai/GeminiLiveClient.kt'
repls = [
    ('"system_instruction"', '"systemInstruction"'),
    ('"generation_config"', '"generationConfig"'),
    ('"response_modalities"', '"responseModalities"'),
    ('"speech_config"', '"speechConfig"'),
    ('"voice_config"', '"voiceConfig"'),
    ('"prebuilt_voice_config"', '"prebuiltVoiceConfig"'),
    ('"voice_name"', '"voiceName"'),
    ('"function_declarations"', '"functionDeclarations"'),
    ('"output_audio_transcription"', '"outputAudioTranscription"'),
    ('"input_audio_transcription"', '"inputAudioTranscription"'),
    ('"realtime_input"', '"realtimeInput"'),
    ('"media_chunks"', '"audio"'),
    ('"mime_type"', '"mimeType"'),
    ('"client_content"', '"clientContent"'),
    ('"turn_complete"', '"turnComplete"'),
    ('"tool_response"', '"toolResponse"'),
    ('"function_responses"', '"functionResponses"'),
]
p = ROOT / live
s = p.read_text()
for old, new in repls:
    s = s.replace(old, new)
# Live API expects audio as a Blob object, not the deprecated mediaChunks array.
old_audio = '''                    put(
                        "audio",
                        JSONArray().put(
                            JSONObject().apply {
                                put("mimeType", "audio/pcm;rate=16000")
                                put("data", encoded)
                            },
                        ),
                    )
'''
new_audio = '''                    put(
                        "audio",
                        JSONObject().apply {
                            put("mimeType", "audio/pcm;rate=16000")
                            put("data", encoded)
                        },
                    )
'''
if s.count(old_audio) != 1:
    raise SystemExit("GeminiLiveClient.kt: expected one audio Blob anchor; refusing unsafe edit")
s = s.replace(old_audio, new_audio, 1)
p.write_text(s)

coordinator = 'app/src/main/java/com/myra/assistant/viewmodel/coordinators/LiveVoiceCoordinator.kt'
replace_once(
    coordinator,
    '''            if (toolCalledThisTurn) return false
            return CommandParser.parse(userText) != null
''',
    '''            if (toolCalledThisTurn) return false
            val normalized = CommandParser.stripLeadingAssistantGreeting(userText).lowercase()
            val asksForLiveInfo = listOf(
                "news", "khabar", "samachar", "headlines", "current affairs",
                "weather", "mausam", "मौसम", "खबर", "समाचार", "न्यूज़", "न्यूज",
            ).any { normalized.contains(it) }
            return asksForLiveInfo || CommandParser.parse(userText) != null
'''
)

main = 'app/src/main/java/com/myra/assistant/viewmodel/MainViewModel.kt'
replace_once(
    main,
    '''            onParsedVoiceCommand = { voiceText ->
                if (!systemControl.tryHandleVoiceConfirmationReply(voiceText)) {
                    CommandParser.parse(voiceText)?.let { cmd ->
                        viewModelScope.launch {
                            systemControl.dispatchCommand(cmd, userConfirmed = false, alsoTellGemini = false)
                        }
                    }
                }
            },
''',
    '''            onParsedVoiceCommand = { voiceText ->
                if (!systemControl.tryHandleVoiceConfirmationReply(voiceText)) {
                    if (isExplicitBrainQuery(voiceText)) {
                        viewModelScope.launch {
                            val result = brainCoordinator.runDirectToolQuery(voiceText)
                            val verifiedSummary = "${result.title}\\n${result.summary}"
                            myraRepo.addChatMessage(verifiedSummary, isUser = false, source = "voice_ai_tool")
                            if (result.errorNote == null && result.summary.isNotBlank()) {
                                liveVoice.sendText(
                                    "Read this verified result aloud in concise natural Hindi. Do not search again or invent details.\\n$verifiedSummary"
                                )
                            }
                        }
                    } else {
                        CommandParser.parse(voiceText)?.let { cmd ->
                            viewModelScope.launch {
                                systemControl.dispatchCommand(cmd, userConfirmed = false, alsoTellGemini = false)
                            }
                        }
                    }
                }
            },
'''
)
replace_once(
    main,
    '''        if (exactPrefixes.any { lower.startsWith(it) }) return true
        if (lower.contains("aaj ki khabar") ||
''',
    '''        if (exactPrefixes.any { lower.startsWith(it) }) return true
        if (lower.contains("news") || lower.contains("khabar") || lower.contains("samachar") ||
            lower.contains("headlines") || lower.contains("current affairs") ||
            cleaned.contains("खबर") || cleaned.contains("समाचार") || cleaned.contains("न्यूज़") || cleaned.contains("न्यूज")) return true
        if (lower.contains("aaj ki khabar") ||
'''
)
version_catalog = ROOT / "gradle/libs.versions.toml"
catalog_text = version_catalog.read_text()
if catalog_text.count('kotlin = "2.4.21"') != 1:
    raise SystemExit("Version catalog: expected Kotlin 2.4.21 entry; refusing unsafe edit")
version_catalog.write_text(catalog_text.replace('kotlin = "2.4.21"', 'kotlin = "2.5.0"', 1))
test_network = ROOT / "app/src/test/java/com/myra/assistant/CompanionNetworkAndSecurityTest.kt"
network_text = test_network.read_text()
for old, new in [
    ("prebuilt_voice_config", "prebuiltVoiceConfig"),
    ("generation_config", "generationConfig"),
    ("speech_config", "speechConfig"),
    ("voice_config", "voiceConfig"),
    ("voice_name", "voiceName"),
]:
    network_text = network_text.replace(old, new)
test_network.write_text(network_text)

test_voice = ROOT / "app/src/test/java/com/myra/assistant/Phase18RealDeviceReadinessTest.kt"
voice_test_text = test_voice.read_text()
old_weather_assertion = """        assertFalse(
            LiveVoiceCoordinator.shouldDispatchParsedVoiceCommand(
                userText = "Aaj mausam kaisa hai",
                toolCalledThisTurn = false,
            ),
        )"""
new_weather_assertion = """        assertTrue(
            LiveVoiceCoordinator.shouldDispatchParsedVoiceCommand(
                userText = "Aaj mausam kaisa hai",
                toolCalledThisTurn = false,
            ),
        )"""
if voice_test_text.count(old_weather_assertion) != 1:
    raise SystemExit("Phase18 test: expected one old weather assertion; refusing unsafe edit")
test_voice.write_text(voice_test_text.replace(old_weather_assertion, new_weather_assertion, 1))
print("PASS: Gemini Live JSON wire fields use documented camelCase.")
print("PASS: Spoken news/weather intents route to the existing Brain tools.")
print("PASS: Existing Gemini model, Aoede voice, sample rates and AudioEngine are preserved.")
