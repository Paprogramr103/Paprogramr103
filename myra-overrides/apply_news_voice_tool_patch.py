from pathlib import Path

ROOT = Path("myra-source")

def replace_once(rel, old, new):
    path = ROOT / rel
    source = path.read_text(encoding="utf-8")
    if new in source:
        return
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{rel}: expected exactly one anchor, found {count}; refusing unsafe edit")
    path.write_text(source.replace(old, new, 1), encoding="utf-8")

registry = "app/src/main/java/com/myra/assistant/ai/ToolRegistry.kt"
replace_once(
    registry,
    '''        ToolDefinition(
            name = "read_recent_notifications",''',
    '''        ToolDefinition(
            name = "fetch_live_news",
            description = "Fetch current, verifiable India/world news headlines from the live News RSS feed. Use this whenever the user asks for today's news, latest headlines, or current affairs. Do not claim you cannot access news; report honestly if the live feed is unavailable.",
            commandType = "FETCH_LIVE_NEWS",
            parameters = mapOf("topic" to ("STRING" to "Optional news topic such as India, world, politics, sports, business, or technology. Leave empty for top India headlines.")),
        ),
        ToolDefinition(
            name = "read_recent_notifications",''',
)

main = "app/src/main/java/com/myra/assistant/viewmodel/MainViewModel.kt"
replace_once(
    main,
    '''import kotlinx.coroutines.launch
import java.util.concurrent.atomic.AtomicBoolean''',
    '''import kotlinx.coroutines.launch
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.atomic.AtomicBoolean''',
)
replace_once(
    main,
    '''            onToolCallReceived = { callId, name, args ->
                systemControl.handleGeminiToolCall(callId, name, args)
            },''',
    '''            onToolCallReceived = { callId, name, args ->
                if (name == "fetch_live_news") {
                    viewModelScope.launch {
                        val topic = args.optString("topic").trim()
                        val query = if (topic.isBlank()) "news India" else "news $topic"
                        val result = brainCoordinator.runDirectToolQuery(query)
                        val links = JSONArray()
                        result.links.forEach { link ->
                            links.put(
                                JSONObject().apply {
                                    put("title", link.title)
                                    put("url", link.url)
                                    put("source", link.source)
                                    put("publishedAt", link.publishedAt)
                                },
                            )
                        }
                        val toolResponse = JSONObject().apply {
                            put("success", result.isLiveNetwork && result.errorNote == null)
                            put("title", result.title)
                            put("summary", result.summary)
                            put("links", links)
                        }
                        liveVoice.sendToolResponse(callId, name, toolResponse)
                        myraRepo.addChatMessage(
                            "${result.title}\\n${result.summary}",
                            isUser = false,
                            source = "ai_tool",
                        )
                    }
                } else {
                    systemControl.handleGeminiToolCall(callId, name, args)
                }
            },''',
)
replace_once(
    main,
    '''            lower.contains("aaj ki khabar") ||
            cleaned.contains("आज की खबर") ||''',
    '''            lower.contains("news") ||
            lower.contains("khabar") ||
            cleaned.contains("खबर") ||
            cleaned.contains("समाचार") ||
            lower.contains("aaj ki khabar") ||
            cleaned.contains("आज की खबर") ||''',
)

live = "app/src/main/java/com/myra/assistant/ai/GeminiLiveClient.kt"
replace_once(
    live,
    '''                - When the user asks to perform phone actions (open/close apps, open Android settings like hotspot/display/battery/permissions/location/notifications, read recent notifications, read/capture screen, tap/type/scroll, switch mood, call, SMS, WhatsApp, torch, volume, maps, parking, barcode scan, device status, PC companion), invoke the declared function tools.''',
    '''                - When the user asks for today's news, latest headlines, current affairs, or news by topic, invoke fetch_live_news. Read the returned verified headlines aloud in the user's language, mention source names, and never claim that you cannot access news. If the feed fails, explain the actual connection/feed error.
                - When the user asks to perform phone actions (open/close apps, open Android settings like hotspot/display/battery/permissions/location/notifications, read recent notifications, read/capture screen, tap/type/scroll, switch mood, call, SMS, WhatsApp, torch, volume, maps, parking, barcode scan, device status, PC companion), invoke the declared function tools.''',
)

voice = "app/src/main/java/com/myra/assistant/viewmodel/coordinators/LiveVoiceCoordinator.kt"
replace_once(
    voice,
    '''            return CommandParser.parse(userText) != null
        }''',
    '''            val lower = userText.lowercase()
            val asksForNews = (lower.contains("news") || lower.contains("khabar") ||
                userText.contains("खबर") || userText.contains("समाचार")) &&
                (lower.contains("aaj") || lower.contains("today") || lower.contains("latest") ||
                    lower.contains("batao") || lower.contains("dikhao") || lower.contains("sunao") ||
                    userText.contains("आज") || userText.contains("बताओ") || userText.contains("दिखाओ"))
            return CommandParser.parse(userText) != null || asksForNews
        }''',
)

test = "app/src/test/java/com/myra/assistant/Phase18RealDeviceReadinessTest.kt"
replace_once(
    test,
    '''        assertFalse(
            LiveVoiceCoordinator.shouldDispatchParsedVoiceCommand(
                userText = "Aaj mausam kaisa hai",
                toolCalledThisTurn = false,
            ),
        )''',
    '''        assertFalse(
            LiveVoiceCoordinator.shouldDispatchParsedVoiceCommand(
                userText = "Aaj mausam kaisa hai",
                toolCalledThisTurn = false,
            ),
        )
        assertTrue(
            LiveVoiceCoordinator.shouldDispatchParsedVoiceCommand(
                userText = "Aaj news batao",
                toolCalledThisTurn = false,
            ),
        )
        assertTrue(
            LiveVoiceCoordinator.shouldDispatchParsedVoiceCommand(
                userText = "आज की ताज़ा खबरें बताओ",
                toolCalledThisTurn = false,
            ),
        )''',
)

print("PASS: live news function, voice transcript fallback, text routing, and regression tests patched.")
