from pathlib import Path

path = Path("myra-source/app/src/main/java/com/myra/assistant/viewmodel/MainViewModel.kt")
source = path.read_text(encoding="utf-8")
old = '''            onParsedVoiceCommand = { voiceText ->
                if (!systemControl.tryHandleVoiceConfirmationReply(voiceText)) {
                    CommandParser.parse(voiceText)?.let { cmd ->
                        viewModelScope.launch {
                            systemControl.dispatchCommand(cmd, userConfirmed = false, alsoTellGemini = false)
                        }
                    }
                }
            },'''
new = '''            onParsedVoiceCommand = { voiceText ->
                if (!systemControl.tryHandleVoiceConfirmationReply(voiceText)) {
                    val cmd = CommandParser.parse(voiceText)
                    if (cmd != null) {
                        viewModelScope.launch {
                            systemControl.dispatchCommand(cmd, userConfirmed = false, alsoTellGemini = false)
                        }
                    } else if (isExplicitBrainQuery(voiceText)) {
                        viewModelScope.launch {
                            val result = brainCoordinator.runDirectToolQuery(voiceText)
                            myraRepo.addChatMessage(
                                "${result.title}\\n${result.summary}",
                                isUser = false,
                                source = "ai_tool",
                            )
                            val spokenResult = if (result.links.isEmpty()) {
                                result.summary
                            } else {
                                result.summary + "\\nSources: " + result.links.take(5).joinToString(". ") { it.source.ifBlank { it.title } }
                            }
                            liveVoice.sendText(
                                "The user's spoken request has been fulfilled using the live tool result below. " +
                                    "Do not say you cannot access news or the web. Read the result naturally and concisely in the user's language: " +
                                    spokenResult,
                            )
                        }
                    }
                }
            },'''
if new not in source:
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"MainViewModel.kt: expected exactly one voice callback anchor, found {count}; refusing unsafe edit")
    path.write_text(source.replace(old, new, 1), encoding="utf-8")
print("PASS: voice fallback now executes the Brain tool and speaks its live result when Live function calling is missed.")
