#!/usr/bin/env python3
from pathlib import Path
import os
import re
import sys

def replace_once(text, old, new, label):
    if new in text:
        return text
    if text.count(old) != 1:
        raise RuntimeError(f"{label}: expected one source anchor")
    return text.replace(old, new, 1)

def patch(root):
    app = root / "app"
    gradle = app / "build.gradle.kts"
    manifest = app / "src/main/AndroidManifest.xml"
    main = app / "src/main/java/com/example/chessoverlay/MainActivity.kt"
    updater_source = Path(__file__).resolve().parents[2] / "work_v3/app/src/main/java/com/example/chessoverlay/AppUpdater.kt"
    for p in (gradle, manifest, main, updater_source):
        if not p.is_file():
            raise RuntimeError(f"Required updater/build file missing: {p}")

    g = gradle.read_text()
    code_match = re.search(r"(?m)^(\s*versionCode\s*=\s*)(\d+)", g)
    if not code_match:
        raise RuntimeError("Could not find a numeric versionCode; refusing to guess")
    current_code = int(code_match.group(2))
    target_code = int(os.environ.get("APP_VERSION_CODE", str(current_code + 1)))
    if target_code < current_code:
        raise RuntimeError(f"Target versionCode {target_code} is older than project versionCode {current_code}")
    g = re.sub(
        r"(?m)^(\s*versionCode\s*=\s*)\d+",
        lambda match: match.group(1) + str(target_code),
        g,
        count=1,
    )
    target_name = os.environ.get("APP_VERSION_NAME", "0.9-auto-update")
    if not re.search(r'(?m)^\s*versionName\s*=\s*"[^"]*"', g):
        raise RuntimeError("Could not find versionName; refusing to guess")
    g = re.sub(
        r'(?m)^(\s*versionName\s*=\s*)"[^"]*"',
        lambda match: match.group(1) + '"' + target_name.replace('"', "") + '"',
        g,
        count=1,
    )
    if 'implementation("androidx.core:core:1.15.0")' not in g:
        g = replace_once(g,
            '    implementation("com.microsoft.onnxruntime:onnxruntime-android:1.32.0")',
            '    implementation("com.microsoft.onnxruntime:onnxruntime-android:1.32.0")\n    implementation("androidx.core:core:1.15.0")',
            "AndroidX Core dependency")
    gradle.write_text(g)

    m = manifest.read_text()
    if "android.permission.INTERNET" not in m:
        m = replace_once(m, '    <uses-permission android:name="android.permission.POST_NOTIFICATIONS" />',
            '    <uses-permission android:name="android.permission.POST_NOTIFICATIONS" />\n'
            '    <uses-permission android:name="android.permission.INTERNET" />\n'
            '    <uses-permission android:name="android.permission.REQUEST_INSTALL_PACKAGES" />',
            "network and install permissions")
    if "com.example.chessoverlay.fileprovider" not in m:
        provider = '''        <provider
            android:name="androidx.core.content.FileProvider"
            android:authorities="com.example.chessoverlay.fileprovider"
            android:exported="false"
            android:grantUriPermissions="true">
            <meta-data
                android:name="android.support.FILE_PROVIDER_PATHS"
                android:resource="@xml/file_paths" />
        </provider>
'''
        m = replace_once(m, "    </application>", provider + "    </application>", "FileProvider")
    # Set the launcher/install display name without changing the package ID.
    app_tag = re.search(r"<application\b[^>]*>", m, flags=re.DOTALL)
    if not app_tag:
        raise RuntimeError("Could not find the application tag to set the app display name")
    tag = app_tag.group(0)
    if re.search(r'\bandroid:label\s*=', tag):
        tag = re.sub(r'\bandroid:label\s*=\s*"[^"]*"', 'android:label="듀오링고 체스 핵"', tag, count=1)
    else:
        tag = tag[:-1] + ' android:label="듀오링고 체스 핵">'
    m = m[:app_tag.start()] + tag + m[app_tag.end():]
    manifest.write_text(m)

    xml = app / "src/main/res/xml/file_paths.xml"
    xml.parent.mkdir(parents=True, exist_ok=True)
    xml.write_text('<?xml version="1.0" encoding="utf-8"?>\n'
        '<paths xmlns:android="http://schemas.android.com/apk/res/android">\n'
        '    <cache-path name="downloaded_updates" path="updates/" />\n'
        '</paths>\n')

    a = main.read_text()
    if "checkForAppUpdates()" not in a:
        a = replace_once(a, "import android.app.Activity\n",
            "import android.app.Activity\nimport android.app.AlertDialog\nimport android.app.ProgressDialog\n", "activity imports")
        a = replace_once(a, "import android.widget.TextView\n",
            "import android.widget.TextView\nimport android.widget.Toast\nimport java.io.File\n", "update imports")
        a = replace_once(a, "    private val requestCapture = 4102\n",
            "    private val requestCapture = 4102\n"
            "    private var pendingUpdateApk: File? = null\n"
            "    private var waitingForInstallerPermission = false\n"
            "    private var updateCheckStarted = false\n", "updater state")
        a = replace_once(a, "        playSplash(splash)\n",
            "        playSplash(splash)\n        root.postDelayed({ checkForAppUpdates() }, 1800L)\n", "launch check")
        a = replace_once(a, "    override fun onResume() {\n        super.onResume()\n",
            "    override fun onResume() {\n        super.onResume()\n        finishInstallerPermissionFlow()\n", "installer permission return")
        methods = r'''    private fun checkForAppUpdates() {
        if (updateCheckStarted || isFinishing) return
        updateCheckStarted = true
        AppUpdater.check(this,
            onUpdateAvailable = { release -> if (!isFinishing) showAppUpdateDialog(release) },
            onNoUpdate = { AppLogger.i("UPDATE", "앱이 최신 버전입니다") },
            onError = { error -> AppLogger.w("UPDATE", "업데이트 확인 실패: " + (error.message ?: "unknown")) })
    }

    private fun showAppUpdateDialog(release: AppUpdater.ReleaseInfo) {
        val message = "새 버전 " + release.versionName + "이 있습니다.\n\n" +
            release.changelog.ifBlank { "버그 수정 및 안정성 개선" } +
            "\n\n다운로드 후 Android 설치 확인 화면이 표시됩니다."
        AlertDialog.Builder(this).setTitle("새 업데이트").setMessage(message)
            .setNegativeButton("나중에", null)
            .setPositiveButton("업데이트") { _, _ -> startAppUpdateDownload(release) }.show()
    }

    private fun startAppUpdateDownload(release: AppUpdater.ReleaseInfo) {
        val progress = ProgressDialog(this).apply {
            setTitle("업데이트 다운로드")
            setMessage("APK 다운로드 및 무결성 확인 중...")
            setProgressStyle(ProgressDialog.STYLE_SPINNER)
            setCancelable(false)
            show()
        }
        AppUpdater.download(this, release) { apk, error ->
            if (isFinishing || isDestroyed) return@download
            progress.dismiss()
            if (apk != null) beginUpdateInstall(apk)
            else AlertDialog.Builder(this).setTitle("업데이트 실패")
                .setMessage(error?.message ?: "APK 다운로드에 실패했습니다.")
                .setPositiveButton("확인", null).show()
        }
    }

    private fun beginUpdateInstall(apk: File) {
        pendingUpdateApk = apk
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O && !packageManager.canRequestPackageInstalls()) {
            waitingForInstallerPermission = true
            Toast.makeText(this, "이 앱의 알 수 없는 앱 설치 권한을 허용해주세요.", Toast.LENGTH_LONG).show()
            startActivity(Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:" + packageName)))
            return
        }
        pendingUpdateApk = null
        launchUpdateInstaller(apk)
    }

    private fun finishInstallerPermissionFlow() {
        if (!waitingForInstallerPermission) return
        waitingForInstallerPermission = false
        val apk = pendingUpdateApk ?: return
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O && !packageManager.canRequestPackageInstalls()) {
            pendingUpdateApk = null
            Toast.makeText(this, "설치 권한이 허용되지 않아 업데이트를 취소했어요.", Toast.LENGTH_LONG).show()
            return
        }
        pendingUpdateApk = null
        launchUpdateInstaller(apk)
    }

    private fun launchUpdateInstaller(apk: File) {
        runCatching { AppUpdater.installApk(this, apk) }.onFailure {
            AppLogger.e("UPDATE", "설치 화면 실행 실패", it)
            Toast.makeText(this, it.message ?: "설치 화면을 열 수 없습니다.", Toast.LENGTH_LONG).show()
        }
    }

'''
        a = replace_once(a, "    private fun dp(value: Int) =", methods + "    private fun dp(value: Int) =", "update methods")
    # Enlarge and embolden both creator credits, while remaining safe on reruns.
    credit_changes = [
        (
            'PremiumUi.text(this, "made by 권희율", 10.5f, PremiumUi.MUTED)',
            'PremiumUi.text(this, "made by 권희율", 13f, PremiumUi.MUTED, true)',
            "home-screen creator credit",
        ),
        (
            'PremiumUi.text(this, "made by 권희율", 11f, PremiumUi.MUTED)',
            'PremiumUi.text(this, "made by 권희율", 13f, PremiumUi.MUTED, true)',
            "splash creator credit",
        ),
    ]
    for old_credit, new_credit, label in credit_changes:
        if old_credit in a:
            if a.count(old_credit) != 1:
                raise RuntimeError(f"{label}: expected exactly one source anchor")
            a = a.replace(old_credit, new_credit, 1)
        elif new_credit not in a:
            raise RuntimeError(f"{label}: source anchor not found")
    expected_credit = 'PremiumUi.text(this, "made by 권희율", 13f, PremiumUi.MUTED, true)'
    if a.count(expected_credit) != 2:
        raise RuntimeError("Creator credit patch did not update both screens")
    a = a.replace("KNIGHT CHESS ASSISTANT  ·  v0.8", "KNIGHT CHESS ASSISTANT  ·  v0.9", 1)
    main.write_text(a)

    print("Updater patch applied")

if __name__ == "__main__":
    if len(sys.argv) != 2: raise SystemExit("Usage: patch_project.py /path/to/work_v3")
    patch(Path(sys.argv[1]).resolve())
