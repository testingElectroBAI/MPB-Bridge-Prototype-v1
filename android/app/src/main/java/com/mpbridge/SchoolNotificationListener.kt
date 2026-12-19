package com.mpbridge

import android.app.Notification
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification
import android.os.Build
import android.os.Bundle
import org.json.JSONArray
import org.json.JSONObject
import java.util.Locale


class SchoolNotificationListener : NotificationListenerService() {
    override fun onListenerConnected() {
        try {
            activeNotifications.orEmpty().forEach(::captureNotification)
        } catch (_: Exception) {
            android.util.Log.e("MPBBridge", "Could not inspect active school notifications")
        }
    }

    override fun onNotificationPosted(sbn: StatusBarNotification) = captureNotification(sbn)

    private fun captureNotification(sbn: StatusBarNotification) {
        if (sbn.packageName != ORIGINAL_PACKAGE) return
        val notification = sbn.notification ?: return
        val extras = notification.extras ?: Bundle.EMPTY
        val title = extras.text(Notification.EXTRA_TITLE)
        val text = extras.text(Notification.EXTRA_TEXT)
        val bigText = extras.text(Notification.EXTRA_BIG_TEXT)
        val subText = extras.text(Notification.EXTRA_SUB_TEXT)
        val summary = extras.text(Notification.EXTRA_SUMMARY_TEXT)
        val lines = extras.textLines(Notification.EXTRA_TEXT_LINES)
        val messages = extras.messages()
        val fields = JSONObject()
            .nullable("title", title)
            .nullable("text", text)
            .nullable("big_text", bigText)
            .nullable("sub_text", subText)
            .nullable("summary_text", summary)
            .put("text_lines", JSONArray(lines))
            .put("messages", JSONArray(messages))
        val rawText = listOfNotNull(title, text, bigText, subText, summary)
            .plus(lines)
            .plus(messages)
            .joinToString("\n")
        val metadata = JSONObject()
            .put("source_package", sbn.packageName)
            .put("notification_key", sbn.key)
            .put("notification_id", sbn.id)
            .nullable("notification_tag", sbn.tag)
            .nullable("group_key", sbn.groupKey)
            .put("is_group", sbn.isGroup)
            .put("post_time_ms", sbn.postTime)
            .put("notification_when_ms", notification.`when`)
            .nullable("category", notification.category)
            .put("flags", notification.flags)
            .put("ongoing", notification.flags and Notification.FLAG_ONGOING_EVENT != 0)
            .put("only_alert_once", notification.flags and Notification.FLAG_ONLY_ALERT_ONCE != 0)
            .put("content", fields)
        if (Build.VERSION.SDK_INT >= 26) metadata.nullable("channel_id", notification.channelId)

        val record = classify(listOfNotNull(title, text, bigText, subText, summary, rawText).joinToString("\n"))
        val capturedAt = utcIso()
        val postedAt = sbn.postTime.takeIf { it > 0 }?.let(::utcIso)
        val contentHash = contentHash(
            listOf(sbn.packageName, sbn.key, sbn.id.toString(), sbn.tag, postedAt, title, text, bigText, rawText, metadata.toString()),
        )
        val capture = Capture(
            id = java.util.UUID.randomUUID().toString(),
            sourcePackage = ORIGINAL_PACKAGE,
            captureMethod = "notification",
            notificationKey = sbn.key,
            notificationId = sbn.id,
            notificationTag = sbn.tag,
            postedAt = postedAt,
            title = title,
            text = text,
            bigText = bigText,
            rawText = rawText,
            rawMetadataJson = metadata.toString(),
            recordType = record.type,
            confidence = record.confidence,
            processingStatus = record.status,
            capturedAt = capturedAt,
            contentHash = contentHash,
        )
        try {
            if (CaptureStore(applicationContext).use { it.insert(capture) }) SyncScheduler.schedule(applicationContext)
        } catch (_: Exception) {
            // Keep school notification text out of logcat.
            android.util.Log.e("MPBBridge", "Could not persist a notification capture")
        }
    }
}

private data class Classification(val type: String, val confidence: Double, val status: String)

private fun classify(content: String): Classification {
    val normalized = content.lowercase(Locale.ROOT)
    val signals = listOf(
        "assignment" to listOf("assignment", "assignments"),
        "homework" to listOf("homework", "home work"),
        "notice" to listOf("notice", "notices"),
        "circular" to listOf("circular", "circulars"),
    )
    val match = signals.firstOrNull { (_, words) -> words.any(normalized::contains) }
    return if (match == null) Classification("other", 0.0, "unclassified")
    else Classification(match.first, 0.60, "classified")
}

private fun Bundle.text(key: String): String? = getCharSequence(key)?.toString()

private fun Bundle.textLines(key: String): List<String> =
    getCharSequenceArray(key)?.mapNotNull { it?.toString() } ?: emptyList()

private fun Bundle.messages(): List<String> {
    val parcelables = getParcelableArray(Notification.EXTRA_MESSAGES) ?: return emptyList()
    return parcelables.mapNotNull { parcelable ->
        val bundle = parcelable as? Bundle ?: return@mapNotNull null
        val text = bundle.getCharSequence("text")?.toString() ?: return@mapNotNull null
        val sender = bundle.getCharSequence("sender")?.toString()
        if (sender.isNullOrBlank()) text else "$sender: $text"
    }
}

private fun JSONObject.nullable(name: String, value: String?): JSONObject = put(name, value ?: JSONObject.NULL)

private const val ORIGINAL_PACKAGE = "com.mpbirlafoundation"
