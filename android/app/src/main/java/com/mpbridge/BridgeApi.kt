package com.mpbridge

import android.net.Uri
import org.json.JSONObject
import java.io.DataOutputStream
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest
import java.security.cert.X509Certificate
import javax.net.ssl.HttpsURLConnection
import javax.net.ssl.SSLContext
import javax.net.ssl.TrustManager
import javax.net.ssl.X509TrustManager


data class ApiResult(val code: Int, val body: String)

class BridgeApi(private val prefs: SecurePrefs) {
    fun pair(code: String, deviceName: String = android.os.Build.MODEL): JSONObject = request(
        path = "/api/pair",
        body = JSONObject()
            .put("pairing_code", code)
            .put("device_name", deviceName)
            .put("device_role", "companion"),
    ).let { result ->
        if (result.code !in 200..299) throw ApiException(result.code, result.body)
        JSONObject(result.body)
    }

    fun upload(capture: Capture): ApiResult {
        val payload = JSONObject()
            .put("id", capture.id)
            .putNullable("source_package", capture.sourcePackage)
            .put("capture_method", capture.captureMethod)
            .putNullable("notification_key", capture.notificationKey)
            .putNullable("notification_id", capture.notificationId)
            .putNullable("notification_tag", capture.notificationTag)
            .putNullable("posted_at", capture.postedAt)
            .putNullable("title", capture.title)
            .putNullable("text", capture.text)
            .putNullable("big_text", capture.bigText)
            .put("raw_text", capture.rawText)
            .put("raw_metadata_json", capture.rawMetadataJson)
            .put("record_type", capture.recordType)
            .put("confidence", capture.confidence)
            .put("processing_status", capture.processingStatus)
            .put("captured_at", capture.capturedAt)
        return request("/api/captures", payload)
    }

    fun uploadAttachment(remoteCaptureId: String, attachment: LocalAttachment): ApiResult {
        val file = File(attachment.path)
        if (!file.isFile || file.length() != attachment.sizeBytes) throw IllegalStateException("Imported file is missing or changed")
        val boundary = "MPB-${java.util.UUID.randomUUID()}"
        val connection = open("/api/captures/$remoteCaptureId/attachments")
        connection.requestMethod = "POST"
        connection.doOutput = true
        connection.setRequestProperty("Authorization", "Bearer ${prefs.token}")
        connection.setRequestProperty("Content-Type", "multipart/form-data; boundary=$boundary")
        DataOutputStream(connection.outputStream).use { output ->
            output.write("--$boundary\r\nContent-Disposition: form-data; name=\"display_name\"\r\n\r\n".toByteArray(Charsets.UTF_8))
            output.write(attachment.displayName.toByteArray(Charsets.UTF_8))
            output.write("\r\n".toByteArray(Charsets.UTF_8))
            output.writeBytes("--$boundary\r\n")
            output.writeBytes("Content-Disposition: form-data; name=\"file\"; filename=\"${safeHeader(attachment.displayName)}\"\r\n")
            output.writeBytes("Content-Type: ${attachment.mimeType}\r\n\r\n")
            file.inputStream().use { it.copyTo(output) }
            output.writeBytes("\r\n--$boundary--\r\n")
        }
        return readResponse(connection)
    }

    private fun request(path: String, body: JSONObject): ApiResult {
        val connection = open(path)
        connection.requestMethod = "POST"
        connection.doOutput = true
        connection.setRequestProperty("Content-Type", "application/json; charset=utf-8")
        prefs.token?.let { connection.setRequestProperty("Authorization", "Bearer $it") }
        connection.outputStream.use { it.write(body.toString().toByteArray(Charsets.UTF_8)) }
        return readResponse(connection)
    }

    private fun open(path: String): HttpURLConnection {
        require(prefs.baseUrl.startsWith("https://", ignoreCase = true)) { "PC connection must use HTTPS" }
        val fingerprint = prefs.certificateFingerprint
        require(fingerprint.matches(Regex("[0-9a-f]{64}"))) { "Enter the PC certificate SHA-256 fingerprint" }
        val url = URL(prefs.baseUrl + path)
        val connection = url.openConnection() as? HttpsURLConnection ?: error("HTTPS is required")
        val trustManager = PinnedTrustManager(fingerprint)
        val ssl = SSLContext.getInstance("TLS").apply { init(null, arrayOf<TrustManager>(trustManager), null) }
        connection.sslSocketFactory = ssl.socketFactory
        connection.connectTimeout = 15_000
        connection.readTimeout = 30_000
        connection.setRequestProperty("Accept", "application/json")
        return connection
    }

    private fun readResponse(connection: HttpURLConnection): ApiResult = try {
        val code = connection.responseCode
        val stream = if (code in 200..299) connection.inputStream else connection.errorStream
        val body = stream?.bufferedReader(Charsets.UTF_8)?.use { it.readText().take(256_000) } ?: ""
        ApiResult(code, body)
    } finally {
        connection.disconnect()
    }

    private fun safeHeader(value: String): String = value
        .replace("\r", "_")
        .replace("\n", "_")
        .replace("\"", "_")
        .map { if (it.code in 32..126) it else '_' }
        .joinToString("")
        .take(180)

    private class PinnedTrustManager(private val fingerprint: String) : X509TrustManager {
        override fun checkClientTrusted(chain: Array<out X509Certificate>?, authType: String?) = Unit

        override fun checkServerTrusted(chain: Array<out X509Certificate>?, authType: String?) {
            val server = chain?.firstOrNull() ?: throw java.security.cert.CertificateException("No server certificate")
            server.checkValidity()
            val actual = MessageDigest.getInstance("SHA-256").digest(server.encoded)
                .joinToString("") { "%02x".format(it) }
            if (actual != fingerprint) throw java.security.cert.CertificateException("PC certificate fingerprint changed")
        }

        override fun getAcceptedIssuers(): Array<X509Certificate> = emptyArray()
    }
}

class ApiException(val statusCode: Int, body: String) : Exception("PC returned HTTP $statusCode${body.takeIf(String::isNotBlank)?.let { ": $it" } ?: ""}")

private fun JSONObject.putNullable(name: String, value: Any?): JSONObject = put(name, value ?: JSONObject.NULL)
