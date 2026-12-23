# Android APK signing policy

This repository uses one permanent Android signing certificate for every APK distributed from v13 onward.

## Permanent certificate

- SHA-256: `15:4D:A9:99:9C:9A:38:10:AE:58:3B:FC:D6:6A:29:60:67:51:8C:01:40:BA:F3:2A:A5:25:97:FA:5F:A5:A4:AC`
- GitHub Actions secret: `ANDROID_DEBUG_KEYSTORE_BASE64`
- Keystore alias: `androiddebugkey`

The private keystore must remain in GitHub Actions Secrets. Never commit it, regenerate it, replace it, or share its contents.

## Required checks

Both `.github/workflows/android.yml` and `.github/workflows/release.yml`:

1. Restore the keystore from `ANDROID_DEBUG_KEYSTORE_BASE64`.
2. Compare its certificate fingerprint against the pinned SHA-256 above.
3. Build the APK using the restored Android debug keystore.
4. Verify the APK's actual signing certificate against the same fingerprint.
5. Stop before artifact upload or release publication if any check fails.

Do not remove or bypass these checks. A failed signing check means the APK must not be distributed.

## Releasing

- The first release using this permanent certificate is v13.
- Create releases with numeric tags such as `v13`, `v14`, `v15`.
- Release tags below v13 are retired.
- Create each release tag from the latest `main` commit so it includes the signing safeguards.
- Use the release workflow's APK asset for distribution. The manual Actions build artifact is also signed with the same permanent certificate.

If the keystore must ever be changed, treat that as a deliberate app-signing migration: update the GitHub secret and the pinned fingerprint in both workflows together, then test installation before publishing. Do not casually rotate the key.
