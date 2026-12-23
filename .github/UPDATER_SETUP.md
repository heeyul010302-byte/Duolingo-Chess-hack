# In-app updater release setup

The app checks the latest public GitHub Release and expects these two assets:

- `chess-overlay.apk`
- `chess-overlay.apk.sha256`

A tag such as `v10` starts `.github/workflows/release.yml`; the number after `v` becomes the Android `versionCode`.

## One-time signing setup

The release workflow uses the stable Android debug keystore at `~/.android/debug.keystore`. Do not commit this file or paste its contents into an issue or pull request.

Create a persistent keystore on a trusted computer:

```bash
keytool -genkeypair -v \
  -keystore chess-overlay-debug.keystore \
  -storepass android \
  -alias androiddebugkey \
  -keypass android \
  -keyalg RSA -keysize 2048 -validity 10000 \
  -dname "CN=Android Debug,O=Android,C=US"
```

Convert it to one line of Base64:

- Linux: `base64 -w 0 chess-overlay-debug.keystore`
- macOS: `base64 < chess-overlay-debug.keystore | tr -d '\n'`
- Windows PowerShell: `[Convert]::ToBase64String([IO.File]::ReadAllBytes("chess-overlay-debug.keystore")) | Set-Clipboard`

In this repository, open **Settings → Secrets and variables → Actions → New repository secret** and add:

- Name: `ANDROID_DEBUG_KEYSTORE_BASE64`
- Value: the Base64 text produced above

Keep a secure backup of the keystore. Future APK updates must be signed with this same key.

## First installation note

Older CI debug APKs may have been signed with temporary keys generated on individual runners. Android will refuse an in-place update when the certificate differs. If the installed APK was signed with a different key, install the first APK signed with the persistent key as a fresh install; back up any app data first. Builds signed with the persistent key can then update normally.

This workflow uses debug signing for personal sideloaded distribution. It is not a production Play Store signing setup.
