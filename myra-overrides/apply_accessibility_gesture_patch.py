from pathlib import Path

ROOT = Path("myra-source")

def patch(rel, old, new):
    path = ROOT / rel
    source = path.read_text(encoding="utf-8")
    if new in source:
        print(f"Already patched: {rel}")
        return
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{rel}: expected one patch anchor, found {count}; refusing unsafe edit")
    path.write_text(source.replace(old, new, 1), encoding="utf-8")
    print(f"Patched {rel}")

patch(
    "app/src/main/java/com/myra/assistant/service/AccessibilityHelperService.kt",
    "import android.accessibilityservice.AccessibilityService\n",
    "import android.accessibilityservice.AccessibilityService\nimport android.accessibilityservice.GestureDescription\nimport android.graphics.Path\n",
)
patch(
    "app/src/main/java/com/myra/assistant/service/AccessibilityHelperService.kt",
    "    fun currentPackageName(): String? {",
    """    /** Dispatches a user-requested swipe through Android Accessibility gestures. */
    fun swipeScreen(direction: String): Boolean {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.N) return false
        val normalized = direction.trim().lowercase()
        if (normalized !in setOf("left", "right", "up", "down")) return false
        val width = resources.displayMetrics.widthPixels.toFloat()
        val height = resources.displayMetrics.heightPixels.toFloat()
        if (width <= 0f || height <= 0f) return false
        val centerX = width * 0.5f
        val centerY = height * 0.5f
        val insetX = (width * 0.12f).coerceAtLeast(48f)
        val insetY = (height * 0.12f).coerceAtLeast(48f)
        val (startX, startY, endX, endY) = when (normalized) {
            "left" -> floatArrayOf(width - insetX, centerY, insetX, centerY)
            "right" -> floatArrayOf(insetX, centerY, width - insetX, centerY)
            "up" -> floatArrayOf(centerX, height - insetY, centerX, insetY)
            else -> floatArrayOf(centerX, insetY, centerX, height - insetY)
        }
        val path = Path().apply {
            moveTo(startX, startY)
            lineTo(endX, endY)
        }
        val gesture = GestureDescription.Builder()
            .addStroke(GestureDescription.StrokeDescription(path, 0L, 350L))
            .build()
        return dispatchGesture(gesture, null, null)
    }

    fun currentPackageName(): String? {""",
)
patch(
    "app/src/main/java/com/myra/assistant/model/AppCommand.kt",
    '        const val SCROLL_UP = "SCROLL_UP"',
    '        const val SCROLL_UP = "SCROLL_UP"\n        const val SWIPE_LEFT = "SWIPE_LEFT"\n        const val SWIPE_RIGHT = "SWIPE_RIGHT"\n        const val SWIPE_UP = "SWIPE_UP"\n        const val SWIPE_DOWN = "SWIPE_DOWN"',
)
patch(
    "app/src/main/java/com/myra/assistant/system/AndroidToolsExecutor.kt",
    "            AppCommand.SCROLL_UP -> scroll(forward = false)",
    """            AppCommand.SCROLL_UP -> scroll(forward = false)
            AppCommand.SWIPE_LEFT -> swipeScreen("left")
            AppCommand.SWIPE_RIGHT -> swipeScreen("right")
            AppCommand.SWIPE_UP -> swipeScreen("up")
            AppCommand.SWIPE_DOWN -> swipeScreen("down")""",
)
patch(
    "app/src/main/java/com/myra/assistant/system/AndroidToolsExecutor.kt",
    "    private suspend fun callPrimeContact(index: Int): ToolExecutionResult {",
    """    private suspend fun swipeScreen(direction: String): ToolExecutionResult {
        val service = AccessibilityHelperService.instance
        if (service == null || !AccessibilityHelperService.isEnabled(context)) {
            withContext(Dispatchers.Main) { telemetry.openAccessibilitySettings() }
            return ToolExecutionResult(false, "MYRA Accessibility is OFF. Enable it to swipe the screen.")
        }
        val dispatched = withContext(Dispatchers.Main) { service.swipeScreen(direction) }
        return ToolExecutionResult(
            dispatched,
            if (dispatched) "Swipe $direction gesture dispatched. The target app decides how to respond."
            else "Could not dispatch swipe $direction on this Android version or screen.",
        )
    }

    private suspend fun callPrimeContact(index: Int): ToolExecutionResult {""",
)
patch(
    "app/src/main/java/com/myra/assistant/ai/ToolRegistry.kt",
    '        ToolDefinition(\n            name = "open_connectivity_settings",',
    """        ToolDefinition(
            name = "swipe_screen",
            description = "Perform a visible user-requested screen swipe using the enabled Android Accessibility service. Direction must be left, right, up, or down.",
            commandType = AppCommand.SWIPE_UP,
            parameters = mapOf("direction" to ("STRING" to "One of: left, right, up, down")),
            requiredParams = listOf("direction"),
        ),
        ToolDefinition(
            name = "open_connectivity_settings",""",
)
patch(
    "app/src/main/java/com/myra/assistant/ai/ToolRegistry.kt",
    '            "open_connectivity_settings" -> {',
    """            "swipe_screen" -> {
                val direction = args.optString("direction", "up").lowercase()
                when (direction) {
                    "left" -> AppCommand(AppCommand.SWIPE_LEFT)
                    "right" -> AppCommand(AppCommand.SWIPE_RIGHT)
                    "down" -> AppCommand(AppCommand.SWIPE_DOWN)
                    else -> AppCommand(AppCommand.SWIPE_UP)
                }
            }
            "open_connectivity_settings" -> {""",
)
patch(
    "app/src/main/java/com/myra/assistant/ai/CommandParser.kt",
    "        if (lower.contains(\"scroll down\") || lower.contains(\"niche scroll\")) {",
    """        // Explicit directional swipes are distinct from semantic scrolling.
        if (lower.contains("swipe left") || lower.contains("baaye swipe") || lower.contains("बाएं स्वाइप")) {
            return AppCommand(AppCommand.SWIPE_LEFT)
        }
        if (lower.contains("swipe right") || lower.contains("daaye swipe") || lower.contains("दाएं स्वाइप")) {
            return AppCommand(AppCommand.SWIPE_RIGHT)
        }
        if (lower.contains("swipe up") || lower.contains("upar swipe") || lower.contains("ऊपर स्वाइप")) {
            return AppCommand(AppCommand.SWIPE_UP)
        }
        if (lower.contains("swipe down") || lower.contains("niche swipe") || lower.contains("नीचे स्वाइप")) {
            return AppCommand(AppCommand.SWIPE_DOWN)
        }

        if (lower.contains("scroll down") || lower.contains("niche scroll")) {""",
)
print("Directional Accessibility swipe patch applied.")
