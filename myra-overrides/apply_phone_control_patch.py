from pathlib import Path
ROOT=Path('myra-source')
def patch(rel, old, new):
    p=ROOT/rel
    s=p.read_text(encoding='utf-8')
    if new in s:
        return
    n=s.count(old)
    if n != 1:
        raise SystemExit(f'{rel}: expected one patch anchor, found {n}; refusing unsafe edit')
    p.write_text(s.replace(old,new,1),encoding='utf-8')

patch('app/src/main/java/com/myra/assistant/model/AppCommand.kt',
'''        const val NETHUNTER_SETUP = "NETHUNTER_SETUP"''',
'''        const val NETHUNTER_SETUP = "NETHUNTER_SETUP"
        const val DEVICE_SETTINGS = "DEVICE_SETTINGS"''')
patch('app/src/main/java/com/myra/assistant/system/AndroidToolsExecutor.kt',
'''            AppCommand.BLUETOOTH_SETTINGS -> openBluetoothSettings()''',
'''            AppCommand.BLUETOOTH_SETTINGS -> openBluetoothSettings()
            AppCommand.DEVICE_SETTINGS -> phoneExtensions.openDeviceSettings(command.params["page"].orEmpty())''')
patch('app/src/main/java/com/myra/assistant/system/PhoneControlExtensions.kt',
'''    fun searchYouTube(rawQuery: String): ToolExecutionResult {''',
'''    /** Opens public Android settings pages; protected changes remain user-controlled. */
    fun openDeviceSettings(rawPage: String): ToolExecutionResult {
        val page = rawPage.trim().lowercase()
        val action = when (page) {
            "display", "screen", "brightness", "display_settings" -> android.provider.Settings.ACTION_DISPLAY_SETTINGS
            "sound", "audio", "volume", "sound_settings" -> android.provider.Settings.ACTION_SOUND_SETTINGS
            "apps", "applications", "app_settings" -> android.provider.Settings.ACTION_APPLICATION_SETTINGS
            "notifications", "notification" -> android.provider.Settings.ACTION_NOTIFICATION_SETTINGS
            "location", "gps" -> android.provider.Settings.ACTION_LOCATION_SOURCE_SETTINGS
            "security", "lock", "screen_lock" -> android.provider.Settings.ACTION_SECURITY_SETTINGS
            "privacy" -> android.provider.Settings.ACTION_PRIVACY_SETTINGS
            "accessibility" -> android.provider.Settings.ACTION_ACCESSIBILITY_SETTINGS
            "wallpaper", "change_wallpaper" -> Intent.ACTION_SET_WALLPAPER
            "wifi" -> android.provider.Settings.ACTION_WIFI_SETTINGS
            "bluetooth" -> android.provider.Settings.ACTION_BLUETOOTH_SETTINGS
            else -> android.provider.Settings.ACTION_SETTINGS
        }
        val intent = Intent(action).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        return runCatching {
            context.startActivity(intent)
            ToolExecutionResult(true, "Opened Android ${page.ifBlank { "general" }} settings. Confirm protected changes on the phone.")
        }.getOrElse {
            if (action != android.provider.Settings.ACTION_SETTINGS) {
                val fallback = runCatching {
                    context.startActivity(Intent(android.provider.Settings.ACTION_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                }.isSuccess
                if (fallback) return ToolExecutionResult(true, "That settings page is unavailable on this Android build; opened general Settings.")
            }
            ToolExecutionResult(false, "Could not open Android Settings: ${it.message}")
        }
    }

    fun searchYouTube(rawQuery: String): ToolExecutionResult {''')
patch('app/src/main/java/com/myra/assistant/ai/ToolRegistry.kt',
'''        ToolDefinition(
            name = "open_connectivity_settings",''',
'''        ToolDefinition(
            name = "open_device_settings_page",
            description = "Open an Android settings page: display, sound, apps, notifications, location, security, privacy, accessibility, wallpaper, Wi-Fi, Bluetooth, or general. Protected changes require user confirmation.",
            commandType = AppCommand.DEVICE_SETTINGS,
            parameters = mapOf("page" to ("STRING" to "Allowlisted Android settings page")),
            requiredParams = listOf("page"),
        ),
        ToolDefinition(
            name = "open_connectivity_settings",''')
patch('app/src/main/java/com/myra/assistant/ai/ToolRegistry.kt',
'''            "open_connectivity_settings" -> {''',
'''            "open_device_settings_page" -> AppCommand(AppCommand.DEVICE_SETTINGS, mapOf("page" to args.optString("page", "general")))
            "open_connectivity_settings" -> {''')
patch('app/src/main/java/com/myra/assistant/ai/CommandParser.kt',
'''        // 8. Accessibility Close / Back / Scroll''',
'''        // 7c. Explicit Android Settings pages and wallpaper picker.
        val settingsPage = when {
            lower.contains("wallpaper") || lower.contains("wall paper") || lower.contains("background badlo") -> "wallpaper"
            lower.contains("display settings") || lower.contains("screen settings") || lower.contains("brightness settings") -> "display"
            lower.contains("sound settings") || lower.contains("audio settings") -> "sound"
            lower.contains("app settings") || lower.contains("applications settings") -> "apps"
            lower.contains("notification settings") -> "notifications"
            lower.contains("location settings") || lower.contains("gps settings") -> "location"
            lower.contains("security settings") || lower.contains("lock settings") -> "security"
            lower.contains("privacy settings") -> "privacy"
            lower.contains("accessibility settings") || lower.contains("accessibility permission") -> "accessibility"
            else -> null
        }
        if (settingsPage != null) return AppCommand(AppCommand.DEVICE_SETTINGS, mapOf("page" to settingsPage))

        // 8. Accessibility Close / Back / Scroll''')
print("MYRA phone-settings automation patch applied.")
