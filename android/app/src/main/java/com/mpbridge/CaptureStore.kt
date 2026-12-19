package com.mpbridge

import android.content.ContentValues
import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper
import java.io.File
import java.security.MessageDigest
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.TimeZone
import java.util.UUID

data class Capture(
    val id: String,
    val sourcePackage: String?,
    val captureMethod: String,
    val notificationKey: String?,
    val notificationId: Int?,
    val notificationTag: String?,
    val postedAt: String?,
    val title: String?,
    val text: String?,
    val bigText: String?,
    val rawText: String,
    val rawMetadataJson: String,
    val recordType: String,
    val confidence: Double,
    val processingStatus: String,
    val capturedAt: String,
    val contentHash: String,
    val syncStatus: String = "pending",
)

data class LocalAttachment(
    val id: String,
    val captureId: String,
    val path: String,
    val displayName: String,
    val mimeType: String,
    val sizeBytes: Long,
    val sha256: String,
    val synced: Boolean,
)

class CaptureStore(context: Context) : SQLiteOpenHelper(context, "captures.sqlite3", null, 1) {
    override fun onCreate(db: SQLiteDatabase) {
        db.execSQL(
            """CREATE TABLE captures (
                id TEXT PRIMARY KEY,
                source_package TEXT,
                capture_method TEXT NOT NULL,
                notification_key TEXT,
                notification_id INTEGER,
                notification_tag TEXT,
                posted_at TEXT,
                title TEXT,
                body_text TEXT,
                big_text TEXT,
                raw_text TEXT NOT NULL,
                raw_metadata_json TEXT NOT NULL,
                record_type TEXT NOT NULL,
                confidence REAL NOT NULL,
                processing_status TEXT NOT NULL,
                captured_at TEXT NOT NULL,
                content_hash TEXT NOT NULL,
                sync_status TEXT NOT NULL,
                last_error TEXT
            )""".trimIndent(),
        )
        db.execSQL(
            "CREATE UNIQUE INDEX notification_dedup ON captures(source_package, notification_key, content_hash) " +
                "WHERE notification_key IS NOT NULL",
        )
        db.execSQL("CREATE INDEX capture_time_idx ON captures(captured_at DESC)")
        db.execSQL(
            """CREATE TABLE attachments (
                id TEXT PRIMARY KEY,
                capture_id TEXT NOT NULL REFERENCES captures(id) ON DELETE CASCADE,
                path TEXT NOT NULL,
                display_name TEXT NOT NULL,
                mime_type TEXT NOT NULL,
                size_bytes INTEGER NOT NULL,
                sha256 TEXT NOT NULL,
                synced INTEGER NOT NULL DEFAULT 0,
                UNIQUE(capture_id, sha256)
            )""".trimIndent(),
        )
    }

    override fun onUpgrade(db: SQLiteDatabase, oldVersion: Int, newVersion: Int) = Unit

    @Synchronized
    fun insert(capture: Capture): Boolean {
        val row = writableDatabase.insertWithOnConflict("captures", null, capture.values(), SQLiteDatabase.CONFLICT_IGNORE)
        return row != -1L
    }

    @Synchronized
    fun insertWithAttachments(capture: Capture, files: List<LocalAttachment>): Boolean {
        val db = writableDatabase
        db.beginTransaction()
        return try {
            val inserted = db.insertWithOnConflict("captures", null, capture.values(), SQLiteDatabase.CONFLICT_IGNORE)
            if (inserted == -1L) return false
            files.forEach { file ->
                if (db.insertWithOnConflict("attachments", null, file.values(), SQLiteDatabase.CONFLICT_IGNORE) == -1L) {
                    throw IllegalStateException("Could not store attachment metadata")
                }
            }
            db.setTransactionSuccessful()
            true
        } finally {
            db.endTransaction()
        }
    }

    @Synchronized
    fun recent(limit: Int = 200): List<Capture> = readableDatabase.rawQuery(
        "SELECT * FROM captures ORDER BY captured_at DESC LIMIT ?", arrayOf(limit.toString()),
    ).use { cursor -> buildList { while (cursor.moveToNext()) add(cursor.capture()) } }

    @Synchronized
    fun pending(): List<Capture> = readableDatabase.rawQuery(
        "SELECT * FROM captures WHERE sync_status IN ('pending', 'retry') ORDER BY captured_at ASC",
        null,
    ).use { cursor -> buildList { while (cursor.moveToNext()) add(cursor.capture()) } }

    @Synchronized
    fun attachments(captureId: String): List<LocalAttachment> = readableDatabase.rawQuery(
        "SELECT * FROM attachments WHERE capture_id = ? AND synced = 0", arrayOf(captureId),
    ).use { cursor -> buildList { while (cursor.moveToNext()) add(cursor.attachment()) } }

    @Synchronized
    fun markAttachmentSynced(id: String) {
        writableDatabase.update("attachments", ContentValues().apply { put("synced", 1) }, "id = ?", arrayOf(id))
    }

    @Synchronized
    fun setSync(id: String, state: String, error: String? = null) {
        writableDatabase.update(
            "captures",
            ContentValues().apply { put("sync_status", state); put("last_error", error) },
            "id = ?", arrayOf(id),
        )
    }

    @Synchronized
    fun requeueBlocked() {
        writableDatabase.execSQL("UPDATE captures SET sync_status = 'pending', last_error = NULL WHERE sync_status = 'blocked'")
    }

    @Synchronized
    fun countBySync(state: String): Int = readableDatabase.rawQuery(
        "SELECT COUNT(*) FROM captures WHERE sync_status = ?", arrayOf(state),
    ).use { cursor -> if (cursor.moveToFirst()) cursor.getInt(0) else 0 }

    private fun Capture.values() = ContentValues().apply {
        put("id", id)
        put("source_package", sourcePackage)
        put("capture_method", captureMethod)
        put("notification_key", notificationKey)
        if (notificationId == null) putNull("notification_id") else put("notification_id", notificationId)
        put("notification_tag", notificationTag)
        put("posted_at", postedAt)
        put("title", title)
        put("body_text", text)
        put("big_text", bigText)
        put("raw_text", rawText)
        put("raw_metadata_json", rawMetadataJson)
        put("record_type", recordType)
        put("confidence", confidence)
        put("processing_status", processingStatus)
        put("captured_at", capturedAt)
        put("content_hash", contentHash)
        put("sync_status", syncStatus)
    }

    private fun LocalAttachment.values() = ContentValues().apply {
        put("id", id); put("capture_id", captureId); put("path", path)
        put("display_name", displayName); put("mime_type", mimeType)
        put("size_bytes", sizeBytes); put("sha256", sha256); put("synced", if (synced) 1 else 0)
    }

    private fun android.database.Cursor.capture() = Capture(
        id = getString(getColumnIndexOrThrow("id")),
        sourcePackage = getString(getColumnIndexOrThrow("source_package")),
        captureMethod = getString(getColumnIndexOrThrow("capture_method")),
        notificationKey = getString(getColumnIndexOrThrow("notification_key")),
        notificationId = getColumnIndexOrThrow("notification_id").let { if (isNull(it)) null else getInt(it) },
        notificationTag = getString(getColumnIndexOrThrow("notification_tag")),
        postedAt = getString(getColumnIndexOrThrow("posted_at")),
        title = getString(getColumnIndexOrThrow("title")),
        text = getString(getColumnIndexOrThrow("body_text")),
        bigText = getString(getColumnIndexOrThrow("big_text")),
        rawText = getString(getColumnIndexOrThrow("raw_text")),
        rawMetadataJson = getString(getColumnIndexOrThrow("raw_metadata_json")),
        recordType = getString(getColumnIndexOrThrow("record_type")),
        confidence = getDouble(getColumnIndexOrThrow("confidence")),
        processingStatus = getString(getColumnIndexOrThrow("processing_status")),
        capturedAt = getString(getColumnIndexOrThrow("captured_at")),
        contentHash = getString(getColumnIndexOrThrow("content_hash")),
        syncStatus = getString(getColumnIndexOrThrow("sync_status")),
    )

    private fun android.database.Cursor.attachment() = LocalAttachment(
        id = getString(getColumnIndexOrThrow("id")),
        captureId = getString(getColumnIndexOrThrow("capture_id")),
        path = getString(getColumnIndexOrThrow("path")),
        displayName = getString(getColumnIndexOrThrow("display_name")),
        mimeType = getString(getColumnIndexOrThrow("mime_type")),
        sizeBytes = getLong(getColumnIndexOrThrow("size_bytes")),
        sha256 = getString(getColumnIndexOrThrow("sha256")),
        synced = getInt(getColumnIndexOrThrow("synced")) != 0,
    )
}

internal fun utcIso(epochMillis: Long = System.currentTimeMillis()): String =
    SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss.SSS'Z'", Locale.US).apply {
        timeZone = TimeZone.getTimeZone("UTC")
    }.format(Date(epochMillis))

internal fun contentHash(parts: List<String?>): String {
    val digest = MessageDigest.getInstance("SHA-256")
    parts.forEach { part ->
        val bytes = (part ?: "").toByteArray(Charsets.UTF_8)
        digest.update((bytes.size ushr 24).toByte())
        digest.update((bytes.size ushr 16).toByte())
        digest.update((bytes.size ushr 8).toByte())
        digest.update(bytes.size.toByte())
        digest.update(bytes)
    }
    return digest.digest().joinToString("") { "%02x".format(it) }
}

internal fun privateAttachment(context: Context, source: android.net.Uri, name: String, mime: String): LocalAttachment? {
    val folder = File(context.filesDir, "imports").apply { mkdirs() }
    val id = UUID.randomUUID().toString()
    val target = File(folder, id)
    val digest = MessageDigest.getInstance("SHA-256")
    var size = 0L
    try {
        val input = context.contentResolver.openInputStream(source) ?: run {
            target.delete()
            return null
        }
        input.use {
            target.outputStream().use { output ->
                val buffer = ByteArray(8192)
                while (true) {
                    val count = it.read(buffer)
                    if (count < 0) break
                    size += count
                    if (size > 20L * 1024 * 1024) throw IllegalArgumentException("File exceeds 20 MiB")
                    digest.update(buffer, 0, count)
                    output.write(buffer, 0, count)
                }
            }
        } ?: return null
    } catch (error: Exception) {
        target.delete()
        throw error
    }
    return LocalAttachment(
        id = id,
        captureId = "",
        path = target.absolutePath,
        displayName = name.take(180),
        mimeType = mime.ifBlank { "application/octet-stream" },
        sizeBytes = size,
        sha256 = digest.digest().joinToString("") { "%02x".format(it) },
        synced = false,
    )
}
