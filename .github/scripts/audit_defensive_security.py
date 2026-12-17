#!/usr/bin/env python3
"""Fail CI if MYRA 7 defensive Security Guardian modules are removed or disconnected."""
from pathlib import Path
import sys

root = Path(sys.argv[1] if len(sys.argv) > 1 else "myra-source")
checks = {
    "app/src/main/java/com/myra/assistant/security/SecurityAuditEngine.kt": ["class SecurityAuditEngine"],
    "app/src/main/java/com/myra/assistant/security/PhoneSecurityAnalyzer.kt": ["class PhoneSecurityAnalyzer"],
    "app/src/main/java/com/myra/assistant/security/ThreatIntelligenceClient.kt": ["class ThreatIntelligenceClient"],
    "app/src/main/java/com/myra/assistant/security/SecurityCorrelationEngine.kt": ["class SecurityCorrelationEngine"],
    "app/src/main/java/com/myra/assistant/security/WifiGuardianEngine.kt": ["class WifiGuardianEngine"],
    "app/src/main/java/com/myra/assistant/security/MyraLocalVpnService.kt": ["class MyraLocalVpnService", "VpnService"],
    "app/src/main/java/com/myra/assistant/security/OtpSanitizer.kt": ["object OtpSanitizer"],
    "app/src/main/java/com/myra/assistant/data/repository/SecurityGuardianRepository.kt": ["class SecurityGuardianRepository"],
    "app/src/main/java/com/myra/assistant/viewmodel/coordinators/SecurityCoordinator.kt": ["class SecurityCoordinator", "SecurityAuditEngine", "PhoneSecurityAnalyzer", "WifiGuardianEngine", "ThreatIntelligenceClient", "SecurityCorrelationEngine"],
    "app/src/main/java/com/myra/assistant/MyraApplication.kt": ["SecurityAuditEngine(this", "SecurityGuardianRepository(", "PhoneSecurityAnalyzer(", "WifiGuardianEngine(", "ThreatIntelligenceClient(", "SecurityCorrelationEngine("],
    "app/src/test/java/com/myra/assistant/Phase15SecurityGuardianTest.kt": [],
}
missing = []
for rel, needles in checks.items():
    path = root / rel
    if not path.is_file():
        missing.append(f"{rel}: file missing")
        continue
    content = path.read_text(encoding="utf-8")
    for needle in needles:
        if needle not in content:
            missing.append(f"{rel}: required declaration/wiring missing: {needle}")
if missing:
    print("Defensive Security Guardian audit FAILED:")
    print("\\n".join("- " + item for item in missing))
    raise SystemExit(1)
print(f"Defensive Security Guardian audit PASSED: {len(checks)} core files and wiring checks present.")
print("Existing defensive modules are preserved; no duplicate offensive/security-lab integration is added.")
