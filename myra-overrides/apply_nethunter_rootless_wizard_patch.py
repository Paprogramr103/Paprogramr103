from pathlib import Path

ROOT = Path("myra-source")
p = ROOT / "app/src/main/java/com/myra/assistant/ui/screens/SecurityMonitorScreen.kt"
s = p.read_text(encoding="utf-8")

imports_anchor = "import androidx.compose.ui.platform.testTag"
imports_new = """import android.content.ClipData
import android.content.ClipboardManager
import android.content.Intent
import android.net.Uri
import android.content.Context
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag"""
if imports_new not in s:
    if s.count(imports_anchor) != 1:
        raise SystemExit("SecurityMonitorScreen imports anchor not unique")
    s = s.replace(imports_anchor, imports_new, 1)

anchor = '''        HorizontalDivider(color = MyraBorderSubtle)

        Text(
            text = "TERMUX READ-ONLY DEFENSIVE PRESETS",'''
insert = '''        HorizontalDivider(color = MyraBorderSubtle)

        NetHunterRootlessSetupCard(inventory)

        HorizontalDivider(color = MyraBorderSubtle)

        Text(
            text = "TERMUX READ-ONLY DEFENSIVE PRESETS",'''
if "private fun NetHunterRootlessSetupCard" not in s:
    if s.count(anchor) != 1:
        raise SystemExit("NetHunter card insertion anchor not unique")
    s = s.replace(anchor, insert, 1)

    s += '''

@Composable
private fun NetHunterRootlessSetupCard(inventory: NetHunterInventory) {
    val context = LocalContext.current
    val termuxInstalled = inventory.packages.any {
        it.packageName == "com.termux" && it.installed
    }
    val guideUrl = "https://www.kali.org/docs/nethunter/nethunter-rootless/"
    val termuxUrl = "https://f-droid.org/packages/com.termux/"
    val termuxApiUrl = "https://f-droid.org/packages/com.termux.api/"
    val storeUrl = "https://store.nethunter.com/"

    fun openUrl(url: String) {
        runCatching {
            context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        }
    }

    SectionCard(
        title = "NETHUNTER ROOTLESS SETUP WIZARD",
        icon = Icons.Default.Terminal,
        accent = MyraCyan,
        modifier = Modifier.testTag("nethunter_rootless_setup_wizard"),
    ) {
        Text(
            text = if (termuxInstalled) {
                "Termux detected. Continue with the official Kali Rootless installer inside Termux, then return here and Refresh to verify."
            } else {
                "Termux is missing. Install the official F-Droid build first. MYRA cannot silently install another app; Android requires your confirmation."
            },
            style = MaterialTheme.typography.bodySmall,
            color = MyraTextSecondary,
        )
        Text(
            text = "Device mode: Non-root. Kali Rootless runs in Termux user-space; it does not provide kernel/root-only features. Keep at least 4 GB free and use Wi-Fi.",
            style = MaterialTheme.typography.bodySmall,
            color = MyraAmber,
        )
        if (!termuxInstalled) {
            OutlinedButton(
                onClick = { openUrl(termuxUrl) },
                modifier = Modifier.fillMaxWidth().testTag("install_termux_fdroid"),
            ) { Text("Install Termux (Official F-Droid)") }
        } else {
            OutlinedButton(
                onClick = {
                    runCatching {
                        val launch = context.packageManager.getLaunchIntentForPackage("com.termux")
                        if (launch != null) context.startActivity(launch)
                        else openUrl(termuxUrl)
                    }
                },
                modifier = Modifier.fillMaxWidth().testTag("open_termux_setup"),
            ) { Text("Open Termux for Rootless Setup") }
        }
        OutlinedButton(
            onClick = { openUrl(guideUrl) },
            modifier = Modifier.fillMaxWidth().testTag("open_kali_official_guide"),
        ) { Text("Open Official Kali Rootless Guide") }
        OutlinedButton(
            onClick = { openUrl(storeUrl) },
            modifier = Modifier.fillMaxWidth().testTag("open_nethunter_store"),
        ) { Text("Open Official NetHunter Store") }
        OutlinedButton(
            onClick = { openUrl(termuxApiUrl) },
            modifier = Modifier.fillMaxWidth().testTag("install_termux_api"),
        ) { Text("Termux:API (Optional)") }

        Text(
            text = "After installing Termux: open it once and complete its first-run setup. Then run the official Kali Rootless commands from the Kali guide. Do not paste commands from unknown sources. When setup finishes, return to MYRA and tap Refresh.",
            style = MaterialTheme.typography.bodySmall,
            color = MyraTextSecondary,
        )
    }
}
'''
p.write_text(s, encoding="utf-8")
print("Added guided NetHunter Rootless setup card with official install and documentation links.")
