from pathlib import Path
B=Path("myra-source/app/src/main/java/com/myra/assistant")
p=B/"system/PhoneControlExtensions.kt"; s=p.read_text()
a=s.index("    fun searchYouTube(rawQuery: String): ToolExecutionResult {"); z=s.index("\n    fun openCamera(",a)
s=s[:a]+'''    fun searchYouTube(rawQuery: String): ToolExecutionResult {
        val query = rawQuery.trim()
        if (query.isEmpty()) {
            val launch = context.packageManager.getLaunchIntentForPackage(PKG_YOUTUBE)
            if (launch != null) return runCatching {
                launch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK); context.startActivity(launch)
                ToolExecutionResult(true, "Opened YouTube.")
            }.getOrElse { ToolExecutionResult(false, "Could not open YouTube: " + it.message) }
        }
        val videoId = extractYouTubeVideoId(query)
        if (videoId != null) {
            val uri = Uri.parse("https://www.youtube.com/watch?v=$videoId")
            val appIntent = Intent(Intent.ACTION_VIEW, uri).apply {
                setPackage(PKG_YOUTUBE); addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            }
            val intent = if (appIntent.resolveActivity(context.packageManager) != null) appIntent
                else Intent(Intent.ACTION_VIEW, uri).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            return runCatching {
                context.startActivity(intent)
                ToolExecutionResult(true, "Opened the requested YouTube video page. Actual playback depends on YouTube/app state and is not confirmed by MYRA.")
            }.getOrElse { ToolExecutionResult(false, "Could not open the YouTube video: " + it.message) }
        }
        val search = Intent(Intent.ACTION_SEARCH).apply {
            setPackage(PKG_YOUTUBE); putExtra(SearchManager.QUERY, query)
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        }
        if (search.resolveActivity(context.packageManager) != null) return runCatching {
            context.startActivity(search)
            ToolExecutionResult(true, "YouTube search opened for '$query'. Choose a result to start playback; MYRA has not verified playback.")
        }.getOrElse { ToolExecutionResult(false, "YouTube search failed: " + it.message) }
        val url = if (query.isEmpty()) "https://www.youtube.com"
            else "https://www.youtube.com/results?search_query=" + Uri.encode(query)
        return runCatching {
            context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            ToolExecutionResult(true, "YouTube search opened in browser for '$query'. Choose a result to play; playback is not confirmed.")
        }.getOrElse { ToolExecutionResult(false, "No app or browser available to open YouTube: " + it.message) }
    }
''' + s[z:]
anchor='        const val PKG_YOUTUBE = "com.google.android.youtube"\n'
helper='''        fun extractYouTubeVideoId(raw: String): String? {
            val value=raw.trim()
            if (value.matches(Regex("^[A-Za-z0-9_-]{11}$"))) return value
            val uri=runCatching { Uri.parse(value) }.getOrNull() ?: return null
            val host=uri.host?.lowercase().orEmpty()
            if (host !in setOf("youtu.be","www.youtube.com","youtube.com","m.youtube.com","music.youtube.com")) return null
            val id=when {
                host=="youtu.be" -> uri.lastPathSegment
                uri.path.equals("/watch",true) -> uri.getQueryParameter("v")
                else -> uri.pathSegments.let { parts ->
                    val i=parts.indexOfFirst { it.lowercase() in setOf("shorts","live","embed","v") }
                    if (i>=0) parts.getOrNull(i+1) else null
                }
            }
            return id?.takeIf { it.matches(Regex("^[A-Za-z0-9_-]{11}$")) }
        }

'''
if "fun extractYouTubeVideoId(" not in s:
    if anchor not in s: raise SystemExit("YouTube constant missing")
    s=s.replace(anchor,helper+anchor,1)
p.write_text(s)
p=B/"system/AndroidToolsExecutor.kt"; s=p.read_text()
lines=s.splitlines(); hits=[i for i,x in enumerate(lines) if 'description = if (msg.isNotEmpty()) "Open $actionLabel to $who:' in x]
if len(hits)!=1: raise SystemExit("WhatsApp confirmation anchor missing")
lines[hits[0]]='                    description = if (msg.isNotEmpty()) "Open $actionLabel to $who with this draft: \\"" + msg.take(80) + "\\"? After WhatsApp opens, review it and tap Send yourself; MYRA will not send automatically." else "Open $actionLabel to $who?",'
p.write_text("\n".join(lines)+"\n")
p=B/"ui/screens/SecurityMonitorScreen.kt"; s=p.read_text()
if "hotspot_client_visibility_card" not in s:
    anchor='    var portInput by remember { mutableStateOf("443") }\n'
    if anchor not in s: raise SystemExit("Security screen state anchor missing")
    s=s.replace(anchor,anchor+'    val hotspotSettingsContext = LocalContext.current\n',1)
    anchor='                // 2. NetHunter & Termux Real Inventory + Defensive Launcher\n'
    item='''                item {
                    SectionCard(
                        title = "HOTSPOT CLIENT VISIBILITY",
                        icon = Icons.Default.Wifi,
                        accent = MyraBlue,
                        modifier = Modifier.testTag("hotspot_client_visibility_card"),
                    ) {
                        Text(
                            text = "Android 15 does not expose the complete tethered-client list to an ordinary non-root app. MYRA will not invent device names or counts. Open Android Hotspot settings to review the information your phone provides.",
                            style = MaterialTheme.typography.bodySmall,
                            color = MyraTextSecondary,
                        )
                        OutlinedButton(
                            onClick = {
                                val tether = Intent("android.settings.TETHER_SETTINGS").addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                                val fallback = Intent(android.provider.Settings.ACTION_WIRELESS_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                                runCatching { hotspotSettingsContext.startActivity(tether) }
                                    .onFailure { runCatching { hotspotSettingsContext.startActivity(fallback) } }
                            },
                            modifier = Modifier.testTag("open_hotspot_settings_button"),
                        ) { Text("OPEN HOTSPOT SETTINGS") }
                    }
                }

'''
    if anchor not in s: raise SystemExit("Hotspot UI insertion anchor missing")
    s=s.replace(anchor,item+anchor,1)
p.write_text(s)
p=Path("myra-source/app/src/test/java/com/myra/assistant/Phase9SosAndConnectTest.kt"); s=p.read_text()
old='''        composeRule.onNodeWithTag("sos_trigger_now_button").performClick()
        assertTrue(triggered)
'''
new='''        composeRule.onNodeWithTag("sos_trigger_now_button").performClick()
        composeRule.onNodeWithTag("sos_immediate_confirmation_dialog").assertIsDisplayed()
        assertTrue(!triggered)
        composeRule.onNodeWithTag("sos_confirm_immediate_button").performClick()
        assertTrue(triggered)
'''
if old not in s: raise SystemExit("SOS test anchor missing")
p.write_text(s.replace(old,new,1))
p=Path("myra-source/app/src/test/java/com/myra/assistant/Phase6PhoneControlTest.kt"); s=p.read_text()
if "youtubeVideoIdExtractionSupportsDirectLinks" not in s:
    case='''    @Test
    fun youtubeVideoIdExtractionSupportsDirectLinks() {
        assertEquals("dQw4w9WgXcQ", PhoneControlExtensions.extractYouTubeVideoId("dQw4w9WgXcQ"))
        assertEquals("dQw4w9WgXcQ", PhoneControlExtensions.extractYouTubeVideoId("https://youtu.be/dQw4w9WgXcQ"))
        assertEquals("dQw4w9WgXcQ", PhoneControlExtensions.extractYouTubeVideoId("https://www.youtube.com/watch?v=dQw4w9WgXcQ"))
        assertEquals("dQw4w9WgXcQ", PhoneControlExtensions.extractYouTubeVideoId("https://www.youtube.com/shorts/dQw4w9WgXcQ"))
        assertNull(PhoneControlExtensions.extractYouTubeVideoId("https://example.com/watch?v=dQw4w9WgXcQ"))
        assertNull(PhoneControlExtensions.extractYouTubeVideoId("Arijit Singh"))
    }

'''
    t=s.rfind("}")
    if t<0: raise SystemExit("Phase6 test class end missing")
    s=s[:t]+case+s[t:]
p.write_text(s)
