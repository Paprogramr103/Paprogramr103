from pathlib import Path

ROOT = Path("myra-source")

def patch(rel, old, new):
    p = ROOT / rel
    s = p.read_text(encoding="utf-8")
    if new in s:
        return
    count = s.count(old)
    if count != 1:
        raise SystemExit(f"{rel}: expected one patch anchor, found {count}; refusing unsafe edit")
    p.write_text(s.replace(old, new, 1), encoding="utf-8")

diag = "app/src/main/java/com/myra/assistant/ui/screens/DiagnosticsAndPermissionsScreen.kt"
patch(diag,
'''import androidx.compose.material3.Surface
import androidx.compose.material3.Text''',
'''import androidx.compose.material3.Surface
import androidx.compose.material3.Slider
import androidx.compose.material3.Text''')

patch(diag,
'''    onOpenBatterySettings: () -> Unit = {},
    onRequestSinglePermission: (String) -> Unit = { onRequestRuntimePermissions() },''',
'''    onOpenBatterySettings: () -> Unit = {},
    voiceOutputVolume: Int = 35,
    onChangeVoiceVolume: (Int) -> Unit = {},
    onRequestSinglePermission: (String) -> Unit = { onRequestRuntimePermissions() },''')

patch(diag,
'''                    Spacer(Modifier.height(6.dp))
                    OutlinedButton(
                        onClick = onOpenBatterySettings,''',
'''                    HorizontalDivider(color = MyraBorderSubtle)
                    Spacer(Modifier.height(10.dp))
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.SpaceBetween,
                    ) {
                        Text("MYRA Voice Volume", style = MaterialTheme.typography.bodyLarge, color = MyraTextPrimary)
                        Text(
                            "$voiceOutputVolume%",
                            style = MaterialTheme.typography.titleMedium,
                            color = MyraCyan,
                            modifier = Modifier.testTag("diagnostics_voice_volume_value"),
                        )
                    }
                    Slider(
                        value = voiceOutputVolume.coerceIn(0, 100).toFloat(),
                        onValueChange = { onChangeVoiceVolume(it.toInt().coerceIn(0, 100)) },
                        valueRange = 0f..100f,
                        steps = 99,
                        modifier = Modifier.fillMaxWidth().testTag("diagnostics_voice_volume_slider"),
                    )
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        TextButton(
                            onClick = { onChangeVoiceVolume((voiceOutputVolume - 5).coerceAtLeast(0)) },
                            modifier = Modifier.testTag("diagnostics_voice_volume_down"),
                        ) { Text("− 5%", color = MyraCyan) }
                        Text("0% = mute • 100% = maximum", style = MaterialTheme.typography.labelSmall, color = MyraTextSecondary)
                        TextButton(
                            onClick = { onChangeVoiceVolume((voiceOutputVolume + 5).coerceAtMost(100)) },
                            modifier = Modifier.testTag("diagnostics_voice_volume_up"),
                        ) { Text("+ 5%", color = MyraCyan) }
                    }
                    Spacer(Modifier.height(6.dp))
                    OutlinedButton(
                        onClick = onOpenBatterySettings,''')

main = "app/src/main/java/com/myra/assistant/ui/main/MainActivity.kt"
patch(main,
'''                                         onOpenBatterySettings = { viewModel.openBatteryOptimizationSettings() },
                                     )''',
'''                                         onOpenBatterySettings = { viewModel.openBatteryOptimizationSettings() },
                                         voiceOutputVolume = settings.voiceOutputVolume,
                                         onChangeVoiceVolume = { viewModel.setVoiceOutputVolume(it) },
                                     )''')

prefs = "app/src/main/java/com/myra/assistant/data/preferences/SecureSettingsRepository.kt"
patch(prefs,
'''voiceOutputVolume = prefs.getInt(KEY_VOICE_OUTPUT_VOLUME, 85).coerceIn(0, 100),''',
'''voiceOutputVolume = prefs.getInt(KEY_VOICE_OUTPUT_VOLUME, 35).coerceIn(0, 100),''')

models = "app/src/main/java/com/myra/assistant/model/MyraModels.kt"
patch(models,
'''    val voiceOutputVolume: Int = 85,''',
'''    val voiceOutputVolume: Int = 35,''')

print("Diagnostics voice-volume controls and quieter 35% fresh-install default applied.")
