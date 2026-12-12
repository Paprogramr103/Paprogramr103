from pathlib import Path

B = Path("myra-source/app/src/main/java/com/myra/assistant")

# Immediate SOS confirmation dialog.
p = B / "ui/screens/SosSafetyScreen.kt"
s = p.read_text()
if "import androidx.compose.material3.AlertDialog" not in s:
    s = s.replace("import androidx.compose.material3.CardDefaults\n", "import androidx.compose.material3.CardDefaults\nimport androidx.compose.material3.AlertDialog\n", 1)
if "import androidx.compose.material3.TextButton" not in s:
    s = s.replace("import androidx.compose.material3.Text\n", "import androidx.compose.material3.Text\nimport androidx.compose.material3.TextButton\n", 1)
anchor = '    var countdownDraft by remember(settings.sosCountdownSeconds) {\n        mutableStateOf(settings.sosCountdownSeconds.toString())\n    }\n\n'
dialog = anchor + '''    var showImmediateSosConfirmation by remember { mutableStateOf(false) }

    if (showImmediateSosConfirmation) {
        AlertDialog(
            onDismissRequest = { showImmediateSosConfirmation = false },
            title = { Text("Confirm emergency SOS") },
            text = { Text("This opens the SOS alert flow and may activate the siren/flashlight and notify paired MYRA devices. Continue only for a real emergency.") },
            confirmButton = {
                Button(
                    onClick = {
                        showImmediateSosConfirmation = false
                        onTriggerImmediateSos()
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = MyraRed),
                    modifier = Modifier.testTag("sos_confirm_immediate_button"),
                ) { Text("CONFIRM SOS") }
            },
            dismissButton = {
                TextButton(
                    onClick = { showImmediateSosConfirmation = false },
                    modifier = Modifier.testTag("sos_cancel_immediate_button"),
                ) { Text("CANCEL") }
            },
            modifier = Modifier.testTag("sos_immediate_confirmation_dialog"),
        )
    }

'''
if s.count(anchor) != 1: raise SystemExit("SOS state anchor missing")
s = s.replace(anchor, dialog, 1)
if s.count("onClick = onTriggerImmediateSos,") != 1: raise SystemExit("SOS trigger anchor missing")
s = s.replace("onClick = onTriggerImmediateSos,", "onClick = { showImmediateSosConfirmation = true },", 1)
p.write_text(s)

# Security findings use existing diagnostic_logs table; no DB migration.
p = B / "model/SecurityModels.kt"
s = p.read_text()
if "data class SecurityFindingRecord(" not in s:
    anchor = "data class SecurityLabState(\n"
    record = '''data class SecurityFindingRecord(
    val id: Long,
    val level: String,
    val tag: String,
    val message: String,
    val timestamp: Long,
)

'''
    if s.count(anchor) != 1: raise SystemExit("Security state anchor missing")
    s = s.replace(anchor, record + anchor, 1)
anchor = '    val toolReadiness: ToolReadinessAssessment? = null,\n    val lastActionStatus: String = "",\n'
if s.count(anchor) != 1: raise SystemExit("Security state fields missing")
s = s.replace(anchor, '    val toolReadiness: ToolReadinessAssessment? = null,\n    val securityFindingHistory: List<SecurityFindingRecord> = emptyList(),\n    val lastActionStatus: String = "",', 1)
p.write_text(s)

p = B / "viewmodel/coordinators/SecurityCoordinator.kt"
s = p.read_text()
if "import com.myra.assistant.model.SecurityFindingRecord" not in s:
    s = s.replace("import com.myra.assistant.model.SecurityLabState\n", "import com.myra.assistant.model.SecurityLabState\nimport com.myra.assistant.model.SecurityFindingRecord\n", 1)
anchor = "    init {\n"
collector = '''    init {
        scope.launch {
            myraRepo.diagnosticLogs.collectLatest { logs ->
                val findings = logs.asSequence()
                    .filter { it.tag == "SecurityFinding" || it.tag == "TlsFinding" || it.tag == "WifiFinding" }
                    .take(40)
                    .map { SecurityFindingRecord(it.id, it.level, it.tag, it.message, it.timestamp) }
                    .toList()
                _state.update { it.copy(securityFindingHistory = findings) }
            }
        }
'''
if s.count(anchor) != 1: raise SystemExit("Security coordinator init missing")
s = s.replace(anchor, collector, 1)
anchor = '''            myraRepo.log(
                "INFO",
                "SecurityLab",
'''
block = '''            result.first.filter { it.status.name == "WARNING" || it.status.name == "CRITICAL" }.forEach { finding ->
                myraRepo.log(
                    if (finding.status.name == "CRITICAL") "CRITICAL" else "WARN",
                    "SecurityFinding",
                    OtpSanitizer.redactIfSensitive("\${finding.title}: \${finding.value}. \${finding.detail}"),
                )
            }
'''
if s.count(anchor) != 1: raise SystemExit("Posture log anchor missing")
s = s.replace(anchor, block + anchor, 1)
anchor = '''            myraRepo.log(
                if (audit.tcpReachable) "INFO" else "WARN",
'''
block = '''            audit.findings.forEach { finding ->
                myraRepo.log("WARN", "TlsFinding", OtpSanitizer.redactIfSensitive("\${audit.host}: $finding"))
            }
'''
if s.count(anchor) != 1: raise SystemExit("TLS log anchor missing")
s = s.replace(anchor, block + anchor, 1)
anchor = '            myraRepo.log("INFO", "WifiAudit", OtpSanitizer.redactIfSensitive(snap.statusMessage))\n'
block = '''            snap.nearbyNetworks.filter { it.securityStatus.name == "WARNING" || it.securityStatus.name == "CRITICAL" }.forEach { network ->
                myraRepo.log(
                    if (network.securityStatus.name == "CRITICAL") "CRITICAL" else "WARN",
                    "WifiFinding",
                    OtpSanitizer.redactIfSensitive("\${network.ssid}: \${network.securityNote}"),
                )
            }
'''
if s.count(anchor) != 1: raise SystemExit("Wi-Fi log anchor missing")
s = s.replace(anchor, block + anchor, 1)
p.write_text(s)

# Render the latest saved findings in Security Monitor.
p = B / "ui/screens/SecurityMonitorScreen.kt"
s = p.read_text()
if "import androidx.compose.material.icons.filled.History" not in s:
    s = s.replace("import androidx.compose.material.icons.filled.Dns\n", "import androidx.compose.material.icons.filled.Dns\nimport androidx.compose.material.icons.filled.History\n", 1)
if "import com.myra.assistant.model.SecurityFindingRecord" not in s:
    s = s.replace("import com.myra.assistant.model.SecurityLabState\n", "import com.myra.assistant.model.SecurityLabState\nimport com.myra.assistant.model.SecurityFindingRecord\n", 1)
anchor = "                // 2. NetHunter & Termux Real Inventory + Defensive Launcher\n"
item = '''                item {
                    SectionCard(
                        title = "SECURITY FINDING HISTORY",
                        icon = Icons.Default.History,
                        accent = MyraAmber,
                        modifier = Modifier.testTag("security_finding_history_card"),
                    ) {
                        if (state.securityFindingHistory.isEmpty()) {
                            Text(
                                text = "No warning findings recorded yet. Run Refresh or a Wi-Fi/TLS audit to populate this history.",
                                style = MaterialTheme.typography.bodySmall,
                                color = MyraTextSecondary,
                            )
                        } else {
                            state.securityFindingHistory.take(20).forEachIndexed { index, finding ->
                                Column(verticalArrangement = Arrangement.spacedBy(3.dp)) {
                                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                                        Text(
                                            text = finding.level,
                                            style = MaterialTheme.typography.labelSmall,
                                            color = if (finding.level == "CRITICAL") MyraRed else MyraAmber,
                                            fontWeight = FontWeight.Bold,
                                        )
                                        Text(finding.tag, style = MaterialTheme.typography.labelSmall, color = MyraCyan)
                                        Spacer(Modifier.weight(1f))
                                        Text(
                                            java.text.DateFormat.getDateTimeInstance(java.text.DateFormat.SHORT, java.text.DateFormat.SHORT).format(java.util.Date(finding.timestamp)),
                                            style = MaterialTheme.typography.labelSmall,
                                            color = MyraTextHint,
                                        )
                                    }
                                    Text(finding.message, style = MaterialTheme.typography.bodySmall, color = MyraTextPrimary)
                                }
                                if (index != state.securityFindingHistory.take(20).lastIndex) {
                                    HorizontalDivider(color = MyraBorderSubtle)
                                }
                            }
                        }
                    }
                }

'''
if s.count(anchor) != 1: raise SystemExit("Security UI insertion anchor missing")
s = s.replace(anchor, item + anchor, 1)
p.write_text(s)

print("Applied immediate SOS confirmation and persistent Security Finding History.")
