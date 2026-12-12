from pathlib import Path

ROOT = Path("myra-source")
path = ROOT / "app/src/main/java/com/myra/assistant/ai/GeminiLiveClient.kt"
s = path.read_text(encoding="utf-8")

def replace_once(old: str, new: str, label: str):
    global s
    count = s.count(old)
    if count != 1:
        raise SystemExit(f"GeminiLiveClient.kt: expected one {label} anchor, found {count}; refusing unsafe edit")
    s = s.replace(old, new, 1)

replace_once(
    "    private var reconnectTask: ScheduledFuture<*>? = null\n",
    "    private var reconnectTask: ScheduledFuture<*>? = null\n    private var setupTimeoutTask: ScheduledFuture<*>? = null\n",
    "setup timeout task",
)
replace_once(
    '                    onLog?.invoke("INFO", "WebSocket transport opened; sending setup payload")\n                    sendSetupMessage(ws)\n',
    '                    onLog?.invoke("INFO", "WebSocket transport opened; sending setup payload")\n                    sendSetupMessage(ws)\n                    scheduleSetupTimeout(ws)\n',
    "WebSocket open timeout scheduling",
)
replace_once(
    "                if (isSetupComplete.compareAndSet(false, true)) {\n                    onLog?.invoke(\"INFO\", \"Gemini Live setupComplete received\")\n",
    "                if (isSetupComplete.compareAndSet(false, true)) {\n                    cancelSetupTimeout()\n                    onLog?.invoke(\"INFO\", \"Gemini Live setupComplete received\")\n",
    "setup completion timeout cancellation",
)
replace_once(
    '                onLog?.invoke("ERROR", "Gemini API error ($code): $msg")\n                onConnectionStateChanged?.invoke(ConnectionState.ERROR, msg)\n                return\n',
    '                cancelSetupTimeout()\n                onLog?.invoke("ERROR", "Gemini API error ($code): $msg")\n                if (code == 400 || code == 401 || code == 403 || code == 404) {\n                    shouldMaintainConnection.set(false)\n                }\n                onConnectionStateChanged?.invoke(ConnectionState.ERROR, msg)\n                return\n',
    "Gemini API error handling",
)
replace_once(
    "    private fun sendSetupMessage(ws: WebSocket) {\n",
    """    private fun scheduleSetupTimeout(ws: WebSocket) {
        cancelSetupTimeout()
        setupTimeoutTask = scheduler.schedule({
            if (webSocket === ws && !isSetupComplete.get() && shouldMaintainConnection.get()) {
                val message = "Gemini Live did not complete setup within 15 seconds. Check internet, API key, model access, and try again."
                onLog?.invoke("ERROR", message)
                ws.cancel()
                if (webSocket === ws) webSocket = null
                isConnecting.set(false)
                scheduleReconnect(message)
            }
        }, SETUP_TIMEOUT_SEC, TimeUnit.SECONDS)
    }

    private fun cancelSetupTimeout() {
        setupTimeoutTask?.cancel(false)
        setupTimeoutTask = null
    }

    private fun sendSetupMessage(ws: WebSocket) {
""",
    "setup timeout methods insertion",
)
replace_once(
    "    private fun cancelSessionTimers() {\n        keepaliveTask?.cancel(false)\n",
    "    private fun cancelSessionTimers() {\n        cancelSetupTimeout()\n        keepaliveTask?.cancel(false)\n",
    "session timer cleanup",
)
replace_once(
    "        private const val RECONNECT_DELAY_SEC = 3L\n",
    "        private const val RECONNECT_DELAY_SEC = 3L\n        private const val SETUP_TIMEOUT_SEC = 15L\n",
    "setup timeout constant",
)

path.write_text(s, encoding="utf-8")
print("Added 15-second Gemini Live setup timeout, timeout cancellation on setup/error, and bounded retry status reporting.")
