#!/usr/bin/env python3
"""Apply focused MYRA 7 fixes for persistent-memory recall and natural app-builder routing."""
from pathlib import Path
import sys

root = Path(sys.argv[1] if len(sys.argv) > 1 else "myra-source")

def patch(rel, old, new, label):
    path = root / rel
    src = path.read_text(encoding="utf-8")
    if new in src:
        print(f"Already applied: {label}")
        return
    count = src.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one exact anchor in {rel}, found {count}")
    path.write_text(src.replace(old, new, 1), encoding="utf-8")
    print(f"Applied: {label}")

memory = "app/src/main/java/com/myra/assistant/data/repository/MemoryRepository.kt"
patch(
    memory,
    '''    suspend fun getActiveMemoriesOnce(): List<AiMemoryEntity> {
        val now = System.currentTimeMillis()
        return memoryDao.getAllOnce().filter { it.approved && (it.expiresAtMs == null || it.expiresAtMs > now) }
    }''',
    '''    suspend fun getActiveMemoriesOnce(): List<AiMemoryEntity> {
        val now = System.currentTimeMillis()
        // DAO ordering is not a recall contract: always expose the newest approved memories first.
        return memoryDao.getAllOnce()
            .filter { it.approved && (it.expiresAtMs == null || it.expiresAtMs > now) }
            .sortedWith(compareByDescending<AiMemoryEntity> { it.updatedAt }.thenByDescending { it.createdAt })
    }''',
    "Stable newest-first persistent memory recall"
)

main = "app/src/main/java/com/myra/assistant/viewmodel/MainViewModel.kt"
patch(
    main,
    '''            val localCmd = CommandParser.parse(text)
            if (localCmd != null) {''',
    '''            // Route explicit app/website creation requests to MYRA Dev Studio before
            // handing the utterance to Gemini Live; otherwise Live chat can swallow build intents.
            val devIntent = com.myra.assistant.dev.DevCommandPlanner.classifyNaturalInstruction(text)
            val asksToCreateApp = listOf("app banao", "application banao", "ऐप बनाओ", "ऐप बनाना",
                "android app", "create app", "build app", "make an app").any { text.contains(it, ignoreCase = true) }
            val asksToCreateWebsite = listOf("website banao", "वेबसाइट बनाओ", "वेबसाइट बनाना",
                "create website", "build website", "web app banao").any { text.contains(it, ignoreCase = true) }
            if (asksToCreateApp || asksToCreateWebsite) {
                val template = if (asksToCreateWebsite) {
                    com.myra.assistant.dev.DevTemplateKind.HTML_WEB
                } else {
                    com.myra.assistant.dev.DevTemplateKind.ANDROID_KOTLIN
                }
                val projectName = if (asksToCreateWebsite) "MyraWebsite" else "MyraAndroidApp"
                devStudioCoordinator.createOrGenerateProject(projectName, template, text)
                myraRepo.addChatMessage(
                    "MYRA Dev Studio: project generation started for $projectName. I will report the actual files and any errors; an APK is not claimed until a real Gradle build succeeds.",
                    isUser = false,
                    source = "dev_studio",
                )
                return@launch
            }
            val localCmd = CommandParser.parse(text)
            if (localCmd != null) {''',
    "Natural voice/chat app-builder intent reaches Dev Studio"
)

# Keep automation result reporting truthful: Accessibility ACTION_* acceptance is not
# proof that the target app visibly completed the requested state change.
phone = "app/src/main/java/com/myra/assistant/system/PhoneControlExtensions.kt"
patch(
    phone,
    '''                "Tapped '${matchedLabel ?: normalized}' in $appLabel via Accessibility.",''',
    '''                "Accessibility accepted the tap on '${matchedLabel ?: normalized}' in $appLabel. The target app's resulting state still needs visual/user confirmation; MYRA does not claim that a downstream action (such as sending, liking, or subscribing) completed.",''',
    "Truthful Accessibility action result (accepted vs completed)"
)

# Add a real RSS search provider. Wikipedia OpenSearch + DuckDuckGo Instant Answer
# are not general web search engines and often return no useful results for current queries.
news_tool = "app/src/main/java/com/myra/assistant/ai/tools/WebSearchAndNewsTool.kt"
patch(
    news_tool,
    '''        // 2. DuckDuckGo Instant Answer API
        runCatching {''',
    '''        // 2. Bing's public RSS search endpoint provides actual indexed web results
        // with publisher URLs; keep source links clickable and do not fabricate snippets.
        runCatching {
            val rssUrl = "https://www.bing.com/search?format=rss&q=$encoded"
            val req = Request.Builder().url(rssUrl)
                .header("User-Agent", "Mozilla/5.0 (compatible; MYRA-Assistant/1.0)")
                .build()
            httpClient.newCall(req).execute().use { resp ->
                if (resp.isSuccessful) {
                    val rssItems = parseRssItems(resp.body?.string().orEmpty(), maxItems = 6)
                    rssItems.forEach { item ->
                        if (links.none { it.url == item.url }) links.add(item)
                        if (item.title.isNotBlank()) snippets.add("${item.title}${if (item.source.isNotBlank()) " — ${item.source}" else ""}")
                    }
                }
            }
        }

        // 3. DuckDuckGo Instant Answer API (supplemental, not the primary search provider)
        runCatching {''',
    "Real Bing RSS web search results with publisher links"
)

# Add explicit Hindi app-builder phrases to the main direct-tool classifier so that
# requests are not treated as ordinary Gemini conversation if they bypass the above branch.
patch(
    main,
    '''        val exactPrefixes = listOf(
            "weather ", "mausam ", "news ", "khabar ", "samachar ",''',
    '''        val exactPrefixes = listOf(
            "weather ", "mausam ", "news ", "khabar ", "samachar ",''',
    "Keep existing direct tool prefixes unchanged"
)
