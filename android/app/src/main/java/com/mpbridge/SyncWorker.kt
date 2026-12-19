package com.mpbridge

import android.content.Context
import androidx.work.Worker
import androidx.work.WorkerParameters
import org.json.JSONObject


class SyncWorker(context: Context, params: WorkerParameters) : Worker(context, params) {
    override fun doWork(): Result {
        val prefs = SecurePrefs(applicationContext)
        if (prefs.token.isNullOrBlank() || prefs.baseUrl.isBlank() || prefs.certificateFingerprint.isBlank()) return Result.success()
        val store = CaptureStore(applicationContext)
        val api = BridgeApi(prefs)
        for (capture in store.pending()) {
            try {
                val response = api.upload(capture)
                if (response.code == 401) {
                    store.setSync(capture.id, "blocked", "Pair this device again")
                    continue
                }
                if (response.code == 409) {
                    store.setSync(capture.id, "conflict", "PC already has this ID with different content")
                    continue
                }
                if (response.code !in 200..299) {
                    if (response.code >= 500 || response.code == 408 || response.code == 429) {
                        store.setSync(capture.id, "retry", "PC unavailable; retry scheduled")
                        return Result.retry()
                    }
                    store.setSync(capture.id, "blocked", "PC rejected this capture (HTTP ${response.code})")
                    continue
                }
                val remoteId = JSONObject(response.body).optString("capture_id", capture.id)
                for (attachment in store.attachments(capture.id)) {
                    val upload = api.uploadAttachment(remoteId, attachment)
                    if (upload.code !in 200..299) {
                        if (upload.code >= 500 || upload.code == 408 || upload.code == 429) {
                            store.setSync(capture.id, "retry", "Attachment transfer will retry")
                            return Result.retry()
                        }
                        store.setSync(capture.id, "blocked", "PC rejected an attachment (HTTP ${upload.code})")
                        continue
                    }
                    store.markAttachmentSynced(attachment.id)
                }
                if (store.attachments(capture.id).isEmpty()) store.setSync(capture.id, "synced")
            } catch (_: ApiException) {
                store.setSync(capture.id, "blocked", "PC request was rejected")
            } catch (_: Exception) {
                store.setSync(capture.id, "retry", "PC unavailable; retry scheduled")
                return Result.retry()
            }
        }
        return Result.success()
    }
}
