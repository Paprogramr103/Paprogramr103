# MYRA verified source fixes

This branch applies a narrowly scoped, fail-closed patch to the source extracted from `myra.zip` during CI.

## Changes
- Root-binary inventory now requires an executable file; a marker path alone is not treated as proof.
- Root-framework markers are reported as possible markers, not verified elevated access. `isRooted` remains false until an explicit, user-approved privilege check exists.
- A shared-storage `nh_files` folder alone is not treated as a Kali chroot; expected root-filesystem marker files are required.
- Termux command dispatch checks `com.termux.permission.RUN_COMMAND` before dispatch.
- MYRA uses `startService` for Termux's external RunCommandService rather than starting it as an external foreground service.
- UI feedback explicitly says dispatch is not proof that Termux completed the command or returned output.
- Security Monitor now persists each device-posture check as a `SecurityFinding` entry in the existing diagnostic history, with severity mapped to INFO/WARN/ERROR.
- Android 14+ boot notification tap now resumes only the background services the user had previously enabled, after rechecking microphone, phone-state, and overlay permissions; the boot receiver itself still does not bypass Android foreground-service restrictions.

## CI behavior
- Pull requests targeting `main` now run the Android build and unit tests.
- The workflow applies the source patch only if every expected original code block matches exactly once. If the ZIP source differs, the patch step fails closed rather than partially changing code.
- On a successful run, CI uploads both the debug APK and a ZIP of the patched source.

## Verification limits
These changes do not prove device-level NetHunter/root availability, Termux execution success, background voice reliability, SOS delivery, or third-party app automation. Those require testing on the target Android device and explicit user permissions.
