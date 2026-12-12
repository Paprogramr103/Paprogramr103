from pathlib import Path

ROOT = Path("myra-source/app/src/main")
BASE = ROOT / "java/com/myra/assistant"
manifest = ROOT / "AndroidManifest.xml"
m = manifest.read_text()
service_decl = '''        <!-- Persistent, user-started Gemini Live microphone session. -->
        <service
            android:name=".service.LiveVoiceForegroundService"
            android:enabled="true"
            android:exported="false"
            android:foregroundServiceType="microphone" />

'''
if ".service.LiveVoiceForegroundService" not in m:
    anchor = '        <!-- Permission-Based Foreground Voice Trigger Service -->\n'
    if m.count(anchor) != 1: raise SystemExit("Manifest service insertion anchor missing")
    m = m.replace(anchor, service_decl + anchor, 1)
manifest.write_text(m)

service = BASE / "service/LiveVoiceForegroundService.kt"
service.write_text('''package com.myra.assistant.service

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import androidx.core.app.NotificationCompat
import androidx.core.content.ContextCompat
import android.Manifest
import android.content.pm.PackageManager
import com.myra.assistant.R
import com.myra.assistant.ui.main.MainActivity

/**
 * Keeps an explicitly user-started Gemini Live session eligible to retain
 * microphone access while MYRA is backgrounded or the screen is locked.
 * The persistent notification is the visible OS indicator; MYRA's in-app
 * mic control remains the way to mute/disconnect the live session.
 */
class LiveVoiceForegroundService : Service() {
    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        val manager = getSystemService(NotificationManager::class.java)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            manager?.createNotificationChannel(
                NotificationChannel(CHANNEL_ID, "MYRA Live Voice", NotificationManager.IMPORTANCE_LOW).apply {
                    description = "Visible indicator while MYRA Live Voice microphone session is active"
                }
            )
        }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            stopSelf()
            return START_NOT_STICKY
        }
        val notification = buildNotification()
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                startForeground(NOTIFICATION_ID, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE)
            } else {
                startForeground(NOTIFICATION_ID, notification)
            }
            isRunning = true
        } catch (_: Exception) {
            isRunning = false
            stopSelf()
            return START_NOT_STICKY
        }
        return START_NOT_STICKY
    }

    private fun buildNotification(): Notification {
        val open = PendingIntent.getActivity(
            this,
            3101,
            Intent(this, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP or Intent.FLAG_ACTIVITY_CLEAR_TOP),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
        )
        return NotificationCompat.Builder(this, CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_myra_notif)
            .setContentTitle("MYRA Live Voice is active")
            .setContentText("Microphone session continues in background. Open MYRA to mute or disconnect.")
            .setContentIntent(open)
            .setOngoing(true)
            .setCategory(NotificationCompat.CATEGORY_SERVICE)
            .setPriority(NotificationCompat.PRIORITY_LOW)
            .build()
    }

    override fun onDestroy() {
        isRunning = false
        stopForeground(STOP_FOREGROUND_REMOVE)
        super.onDestroy()
    }

    companion object {
        const val CHANNEL_ID = "myra_live_voice_foreground"
        const val NOTIFICATION_ID = 3100
        @Volatile var isRunning: Boolean = false
            private set
    }
}
''')

p = BASE / "viewmodel/coordinators/LiveVoiceCoordinator.kt"
s = p.read_text()
if "import com.myra.assistant.service.LiveVoiceForegroundService" not in s:
    anchor = "import com.myra.assistant.model.PersonalityMode\n"
    if s.count(anchor) != 1: raise SystemExit("LiveVoice import anchor missing")
    s = s.replace(anchor, anchor + "import com.myra.assistant.service.LiveVoiceForegroundService\n", 1)

if "liveVoiceForegroundRequested" not in s:
    anchor = "    fun onAppPaused() {"
    if s.count(anchor) != 1: raise SystemExit("foreground request state insertion anchor missing")
    s = s.replace(anchor, "    private var liveVoiceForegroundRequested: Boolean = false\\n\\n" + anchor, 1)

old = '''    fun onAppPaused() {
        audioEngine?.setMuted(true)
        releaseEngineRecording()
    }
'''
new = '''    fun onAppPaused() {
        // A user-started microphone FGS keeps the live session alive while the
        // Activity is backgrounded. Do not mute/release the AudioRecord here.
        if (isVoiceMicOwned && liveVoiceForegroundRequested) return
        audioEngine?.setMuted(true)
        releaseEngineRecording()
    }
'''
if s.count(old) != 1: raise SystemExit("onAppPaused anchor missing")
s = s.replace(old, new, 1)

old = '''    private fun acquireAndStartEngineRecording(): Boolean {
        val engine = audioEngine ?: return false
        if (!onBeforeAcquireMic()) {
            return false
        }
        val started = engine.startRecording()
        isVoiceMicOwned = started
'''
new = '''    private fun acquireAndStartEngineRecording(): Boolean {
        val engine = audioEngine ?: return false
        if (!onBeforeAcquireMic()) return false
        val serviceStarted = runCatching {
            app.startForegroundService(
                android.content.Intent(app, LiveVoiceForegroundService::class.java)
            )
        }.isSuccess
        if (!serviceStarted) {
            liveVoiceForegroundRequested = false
            scope.launch { myraRepo.log("ERROR", "LiveVoiceFGS", "Android blocked the microphone foreground service start.") }
            return false
        }
        liveVoiceForegroundRequested = true
        val started = engine.startRecording()
        if (!started) {
            liveVoiceForegroundRequested = false
            runCatching { app.stopService(android.content.Intent(app, LiveVoiceForegroundService::class.java)) }
        }
        isVoiceMicOwned = started
'''
if s.count(old) != 1: raise SystemExit("acquireAndStartEngineRecording anchor missing")
s = s.replace(old, new, 1)

old = '''    private fun releaseEngineRecording() {
        audioEngine?.stopRecording()
        val wasOwned = isVoiceMicOwned
        isVoiceMicOwned = false
'''
new = '''    private fun releaseEngineRecording() {
        audioEngine?.stopRecording()
        liveVoiceForegroundRequested = false
        runCatching { app.stopService(android.content.Intent(app, LiveVoiceForegroundService::class.java)) }
        val wasOwned = isVoiceMicOwned
        isVoiceMicOwned = false
'''
if s.count(old) != 1: raise SystemExit("releaseEngineRecording anchor missing")
s = s.replace(old, new, 1)
old = """    fun release() {
        bluetoothAudioRouter.clearCommunicationRoute()
"""
new = """    fun release() {
        liveVoiceForegroundRequested = false
        runCatching { app.stopService(android.content.Intent(app, LiveVoiceForegroundService::class.java)) }
        bluetoothAudioRouter.clearCommunicationRoute()
"""
if s.count(old) != 1: raise SystemExit("release anchor missing")
s = s.replace(old, new, 1)
p.write_text(s)

print("Added visible microphone foreground service for user-started Gemini Live sessions.")
