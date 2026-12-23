package com.example.chessoverlay

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Handler
import android.os.Looper
import androidx.core.content.FileProvider
import org.json.JSONObject
import java.io.File
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest
import java.util.concurrent.Executors

object AppUpdater {
    private const val RELEASE_API_URL =
        "https://api.github.com/repos/heeyul010302-byte/Duolingo-Chess-hack/releases/latest"
    private const val APK_ASSET_NAME = "chess-overlay.apk"
    private const val SHA_ASSET_NAME = "chess-overlay.apk.sha256"
    private const val CONNECT_TIMEOUT_MS = 15_000
    private const val READ_TIMEOUT_MS = 30_000

    private val executor = Executors.newSingleThreadExecutor()
    private val mainHandler = Handler(Looper.getMainLooper())

    data class ReleaseInfo(
        val versionCode: Int,
        val versionName: String,
        val apkUrl: String,
        val sha256: String,
        val changelog: String
    )

    fun check(
        context: Context,
        onUpdateAvailable: (ReleaseInfo) -> Unit,
        onNoUpdate: () -> Unit,
        onError: (Throwable) -> Unit
    ) {
        val appContext = context.applicationContext
        executor.execute {
            try {
                val json = JSONObject(readHttpsText(RELEASE_API_URL, githubApi = true))
                val tag = json.optString("tag_name")
                val versionCode = Regex("^v?(\\d+)").find(tag)
                    ?.groupValues?.get(1)?.toIntOrNull()
                    ?: throw IOException("Release tag must begin with its versionCode, e.g. v10")

                if (versionCode.toLong() <= installedVersionCode(appContext)) {
                    mainHandler.post(onNoUpdate)
                    return@execute
                }

                val assets = json.optJSONArray("assets")
                    ?: throw IOException("Release assets are missing")
                var apkUrl: String? = null
                var shaUrl: String? = null
                for (i in 0 until assets.length()) {
                    val asset = assets.getJSONObject(i)
                    when (asset.optString("name")) {
                        APK_ASSET_NAME -> apkUrl = asset.optString("browser_download_url")
                        SHA_ASSET_NAME -> shaUrl = asset.optString("browser_download_url")
                    }
                }

                val safeApkUrl = apkUrl ?: throw IOException("Release is missing " + APK_ASSET_NAME)
                val safeShaUrl = shaUrl ?: throw IOException("Release is missing " + SHA_ASSET_NAME)
                requireHttpsGithubUrl(safeApkUrl)
                requireHttpsGithubUrl(safeShaUrl)

                val shaText = readHttpsText(safeShaUrl)
                val sha = Regex("(?i)\\b([0-9a-f]{64})\\b").find(shaText)
                    ?.groupValues?.get(1)
                    ?: throw IOException("SHA-256 file is invalid")

                val release = ReleaseInfo(
                    versionCode = versionCode,
                    versionName = json.optString("name").ifBlank { tag },
                    apkUrl = safeApkUrl,
                    sha256 = sha.lowercase(),
                    changelog = json.optString("body").trim()
                )
                mainHandler.post { onUpdateAvailable(release) }
            } catch (error: Exception) {
                mainHandler.post { onError(error) }
            }
        }
    }

    fun download(
        context: Context,
        release: ReleaseInfo,
        onComplete: (File?, Throwable?) -> Unit
    ) {
        val appContext = context.applicationContext
        executor.execute {
            var result: File? = null
            var failure: Throwable? = null
            try {
                requireHttpsGithubUrl(release.apkUrl)
                val folder = File(appContext.cacheDir, "updates")
                if (!folder.exists() && !folder.mkdirs()) {
                    throw IOException("Could not create update folder")
                }
                val apk = File(folder, APK_ASSET_NAME)
                val connection = URL(release.apkUrl).openConnection() as HttpURLConnection
                try {
                    connection.instanceFollowRedirects = true
                    connection.connectTimeout = CONNECT_TIMEOUT_MS
                    connection.readTimeout = READ_TIMEOUT_MS
                    connection.requestMethod = "GET"
                    connection.setRequestProperty("User-Agent", "KnightChessAssistant-Android")
                    connection.setRequestProperty("Accept", "application/octet-stream")

                    val code = connection.responseCode
                    if (code !in 200..299) {
                        throw IOException("APK download failed (HTTP " + code + ")")
                    }
                    val digest = MessageDigest.getInstance("SHA-256")
                    connection.inputStream.buffered().use { input ->
                        apk.outputStream().buffered().use { output ->
                            val buffer = ByteArray(64 * 1024)
                            while (true) {
                                val count = input.read(buffer)
                                if (count < 0) break
                                digest.update(buffer, 0, count)
                                output.write(buffer, 0, count)
                            }
                        }
                    }
                    val actualSha = digest.digest().joinToString("") { "%02x".format(it) }
                    if (!actualSha.equals(release.sha256, ignoreCase = true)) {
                        apk.delete()
                        throw IOException("APK SHA-256 verification failed")
                    }
                    if (!apk.isFile || apk.length() < 1024L) {
                        apk.delete()
                        throw IOException("Downloaded APK is empty or incomplete")
                    }
                    result = apk
                } finally {
                    connection.disconnect()
                }
            } catch (error: Exception) {
                failure = error
            }
            mainHandler.post { onComplete(result, failure) }
        }
    }

    fun installApk(activity: Activity, apk: File) {
        if (!apk.isFile) throw IOException("Update APK file was not found")
        val uri = FileProvider.getUriForFile(
            activity,
            activity.packageName + ".fileprovider",
            apk
        )
        val installIntent = Intent(Intent.ACTION_VIEW).apply {
            setDataAndType(uri, "application/vnd.android.package-archive")
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        }
        activity.startActivity(installIntent)
    }

    private fun installedVersionCode(context: Context): Long {
        val info = context.packageManager.getPackageInfo(context.packageName, 0)
        if (Build.VERSION.SDK_INT >= 28) return info.longVersionCode
        @Suppress("DEPRECATION")
        val legacyVersionCode = info.versionCode
        return legacyVersionCode.toLong()
    }

    private fun readHttpsText(address: String, githubApi: Boolean = false): String {
        if (Uri.parse(address).scheme != "https") {
            throw IOException("Only HTTPS update sources are allowed")
        }
        val connection = URL(address).openConnection() as HttpURLConnection
        try {
            connection.instanceFollowRedirects = true
            connection.connectTimeout = CONNECT_TIMEOUT_MS
            connection.readTimeout = READ_TIMEOUT_MS
            connection.requestMethod = "GET"
            connection.setRequestProperty("User-Agent", "KnightChessAssistant-Android")
            if (githubApi) {
                connection.setRequestProperty("Accept", "application/vnd.github+json")
                connection.setRequestProperty("X-GitHub-Api-Version", "2022-11-28")
            }
            val code = connection.responseCode
            if (code !in 200..299) {
                throw IOException("Update check failed (HTTP " + code + ")")
            }
            return connection.inputStream.bufferedReader(Charsets.UTF_8).use { it.readText() }
        } finally {
            connection.disconnect()
        }
    }

    private fun requireHttpsGithubUrl(address: String) {
        val uri = Uri.parse(address)
        if (uri.scheme != "https" || uri.host != "github.com") {
            throw IOException("Release asset URL is not a trusted GitHub HTTPS URL")
        }
    }
}
