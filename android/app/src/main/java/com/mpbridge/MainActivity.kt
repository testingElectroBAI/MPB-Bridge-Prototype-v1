package com.mpbridge

import android.app.Activity
import android.app.NotificationManager
import android.content.ComponentName
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.webkit.MimeTypeMap
import android.database.Cursor
import android.view.View
import android.view.ViewGroup
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import org.json.JSONObject
import java.io.File
import java.util.UUID
import java.util.concurrent.Executors


class MainActivity : Activity() {
    private val io = Executors.newSingleThreadExecutor()
    private lateinit var store: CaptureStore
    private lateinit var prefs: SecurePrefs
    private lateinit var page: LinearLayout
    private var message: TextView? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        store = CaptureStore(applicationContext)
        prefs = SecurePrefs(applicationContext)
        SyncScheduler.ensurePeriodic(this)
        render()
        processShareIntent(intent)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        processShareIntent(intent)
    }

    override fun onResume() {
        super.onResume()
        if (::page.isInitialized) render()
    }

    override fun onDestroy() {
        io.shutdown()
        super.onDestroy()
    }

    private fun render() {
        page = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(20), dp(20), dp(20), dp(16))
        }
        page.addView(text("MPB Bridge", 28f, true))
        page.addView(text("School updates from your phone to this PC", 15f))
        message = text("", 14f).also { page.addView(it) }
        if (prefs.token.isNullOrBlank()) renderPairing() else renderCaptures()
        val scroll = ScrollView(this).apply { addView(page) }
        setContentView(scroll)
    }

    private fun renderPairing() {
        page.addView(text("Connect to your PC", 21f, true).withTop(22))
        page.addView(text("Use the PC's private HTTPS address, certificate fingerprint and one-time pairing code. The code expires after ten minutes."))
        val address = input("PC HTTPS address, for example https://192.168.1.20:8766", prefs.baseUrl)
        val fingerprint = input("PC certificate SHA-256 fingerprint", prefs.certificateFingerprint)
        val pairingCode = input("One-time pairing code")
        page.addView(address)
        page.addView(fingerprint)
        page.addView(pairingCode)
        val pair = button("Pair this phone")
        pair.setOnClickListener {
            val url = address.text.toString().trim().trimEnd('/')
            val pin = fingerprint.text.toString().filterNot { it == ':' || it.isWhitespace() }.lowercase()
            val code = pairingCode.text.toString().trim()
            if (!url.startsWith("https://") || !pin.matches(Regex("[0-9a-f]{64}")) || code.length < 16) {
                showMessage("Enter an HTTPS address, 64-character certificate fingerprint and current pairing code.")
                return@setOnClickListener
            }
            prefs.baseUrl = url
            prefs.certificateFingerprint = pin
            pair.isEnabled = false
            showMessage("Checking the PC certificate and pairing code…")
            io.execute {
                try {
                    val result = BridgeApi(prefs).pair(code)
                    prefs.deviceId = result.getString("device_id")
                    prefs.token = result.getString("access_token")
                    store.requeueBlocked()
                    SyncScheduler.schedule(applicationContext)
                    runOnUiThread { render() }
                } catch (_: Exception) {
                    runOnUiThread {
                        pair.isEnabled = true
                        showMessage("Pairing failed. Check the address, fingerprint, code and PC availability.")
                    }
                }
            }
        }
        page.addView(pair)
    }

    private fun renderCaptures() {
        page.addView(text("Automatic capture", 21f, true).withTop(22))
        val access = notificationAccessGranted()
        page.addView(text(
            if (access) "Notification access is on for this device." else "Notification access is off. Bridge cannot capture school notifications until you enable it.",
            15f,
        ))
        page.addView(button(if (access) "Review notification access" else "Enable notification access").apply {
            setOnClickListener { startActivity(Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS)) }
        })
        page.addView(button("Import a document").apply { setOnClickListener { pickDocument() } })
        page.addView(button("Sync now").apply {
            setOnClickListener {
                SyncScheduler.schedule(applicationContext)
                showMessage("Sync queued. It will run when a network is available and the PC is reachable.")
            }
        })
        page.addView(button("Change PC connection").apply {
            setOnClickListener { prefs.clearPairing(); render() }
        })
        val pending = store.countBySync("pending") + store.countBySync("retry")
        val synced = store.countBySync("synced")
        val blocked = store.countBySync("blocked") + store.countBySync("conflict")
        page.addView(text("$pending waiting · $synced synced · $blocked need attention", 14f).withTop(12))
        page.addView(text("Recent captures", 21f, true).withTop(22))
        val captures = store.recent()
        if (captures.isEmpty()) page.addView(text("No captures yet. New notifications from M P Birla Foundation will appear here."))
        captures.forEach { capture ->
            val title = capture.title?.takeIf(String::isNotBlank) ?: capture.rawText.lineSequence().firstOrNull().orEmpty().ifBlank { "Captured update" }
            val snippet = capture.rawText.replace('\n', ' ').take(180)
            val confidence = if (capture.confidence > 0) " · heuristic keyword match" else " · unclassified"
            val source = if (capture.captureMethod == "notification") "School app notification" else "User ${capture.captureMethod}"
            page.addView(text("$title\n$snippet\n${capture.recordType} · $source · ${capture.capturedAt}\n${capture.syncStatus}$confidence", 14f)
                .withTop(12)
                .apply { setPadding(dp(12), dp(10), dp(12), dp(10)); setBackgroundColor(0xFFF1F4F8.toInt()) })
        }
    }

    private fun processShareIntent(incoming: Intent?) {
        if (incoming?.action != Intent.ACTION_SEND && incoming?.action != Intent.ACTION_SEND_MULTIPLE) return
        val textValue = incoming.getCharSequenceExtra(Intent.EXTRA_TEXT)?.toString()
        val uris = linkedSetOf<Uri>()
        incoming.getParcelableExtra<Uri>(Intent.EXTRA_STREAM)?.let(uris::add)
        incoming.clipData?.let { clip ->
            for (index in 0 until clip.itemCount) clip.getItemAt(index).uri?.let(uris::add)
        }
        @Suppress("DEPRECATION")
        (incoming.getParcelableArrayListExtra<Uri>(Intent.EXTRA_STREAM) ?: emptyList()).forEach(uris::add)
        if (textValue.isNullOrBlank() && uris.isEmpty()) return
        io.execute {
            val saved = try {
                saveShare(textValue.orEmpty(), uris.toList(), "share")
                true
            } catch (_: Exception) {
                false
            }
            runOnUiThread {
                render()
                showMessage(if (saved) "Shared content saved locally; automatic sync is queued." else "The shared item could not be copied. Try importing it from Files instead.")
            }
        }
    }

    private fun pickDocument() {
        val picker = Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
            addCategory(Intent.CATEGORY_OPENABLE)
            type = "*/*"
            putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true)
        }
        startActivityForResult(picker, REQUEST_DOCUMENT)
    }

    @Deprecated("Uses the platform document picker without an additional AndroidX activity dependency")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode != REQUEST_DOCUMENT || resultCode != RESULT_OK || data == null) return
        val uris = linkedSetOf<Uri>()
        data.data?.let(uris::add)
        data.clipData?.let { clip -> for (index in 0 until clip.itemCount) clip.getItemAt(index).uri?.let(uris::add) }
        if (uris.isEmpty()) return
        io.execute {
            val saved = try {
                saveShare("", uris.toList(), "document")
                true
            } catch (_: Exception) {
                false
            }
            runOnUiThread {
                render()
                showMessage(if (saved) "Imported ${uris.size} file(s); sync is queued." else "The file could not be copied. Files larger than 20 MiB are not accepted.")
            }
        }
    }

    private fun saveShare(text: String, uris: List<Uri>, method: String) {
        val id = UUID.randomUUID().toString()
        val files = mutableListOf<LocalAttachment>()
        try {
            uris.forEach { uri ->
                val displayName = displayName(uri) ?: "shared-file"
                val extension = displayName.substringAfterLast('.', "").lowercase()
                val mime = contentResolver.getType(uri)
                    ?: MimeTypeMap.getSingleton().getMimeTypeFromExtension(extension)
                    ?: "application/octet-stream"
                val attachment = privateAttachment(applicationContext, uri, displayName, mime)
                    ?: throw IllegalStateException("Could not open selected file")
                files.add(attachment.copy(captureId = id))
            }
            val recordTitle = if (text.isNotBlank()) text.lineSequence().firstOrNull()?.take(180) else files.firstOrNull()?.displayName
            val raw = buildString {
                if (text.isNotBlank()) append(text)
                files.forEach { if (isNotEmpty()) append('\n'); append("Imported file: ").append(it.displayName) }
            }
            val metadata = JSONObject()
                .put("capture_method", method)
                .put("shared_file_count", files.size)
            val record = Capture(
                id = id,
                sourcePackage = null,
                captureMethod = method,
                notificationKey = null,
                notificationId = null,
                notificationTag = null,
                postedAt = null,
                title = recordTitle,
                text = text.ifBlank { null },
                bigText = null,
                rawText = raw,
                rawMetadataJson = metadata.toString(),
                recordType = "other",
                confidence = 0.0,
                processingStatus = "unclassified",
                capturedAt = utcIso(),
                contentHash = contentHash(listOf(method, text, files.joinToString { it.sha256 })),
            )
            if (!store.insertWithAttachments(record, files)) throw IllegalStateException("Could not store imported item")
        } catch (error: Exception) {
            files.forEach { File(it.path).delete() }
            throw error
        }
        SyncScheduler.schedule(applicationContext)
    }

    private fun displayName(uri: Uri): String? = contentResolver.query(uri, null, null, null, null)?.use { cursor: Cursor ->
        val index = cursor.getColumnIndex(android.provider.OpenableColumns.DISPLAY_NAME)
        if (cursor.moveToFirst() && index >= 0) cursor.getString(index) else null
    }

    private fun notificationAccessGranted(): Boolean {
        val component = ComponentName(this, SchoolNotificationListener::class.java)
        return if (Build.VERSION.SDK_INT >= 27) {
            getSystemService(NotificationManager::class.java).isNotificationListenerAccessGranted(component)
        } else {
            val enabled = Settings.Secure.getString(contentResolver, "enabled_notification_listeners").orEmpty()
            enabled.split(':').any { it == component.flattenToString() }
        }
    }

    private fun input(label: String, value: String = ""): EditText = EditText(this).apply {
        hint = label
        setText(value)
        textSize = 14f
        layoutParams = marginParams(top = 8)
    }

    private fun button(label: String): Button = Button(this).apply {
        text = label
        layoutParams = marginParams(top = 8)
    }

    private fun text(value: String, size: Float = 15f, bold: Boolean = false): TextView = TextView(this).apply {
        text = value
        textSize = size
        if (bold) setTypeface(typeface, android.graphics.Typeface.BOLD)
        setTextColor(0xFF15202B.toInt())
        layoutParams = marginParams(top = 5)
    }

    private fun TextView.withTop(value: Int): TextView = apply { layoutParams = marginParams(top = value) }

    private fun marginParams(top: Int = 0): LinearLayout.LayoutParams =
        LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply {
            topMargin = dp(top)
        }

    private fun dp(value: Int): Int = (value * resources.displayMetrics.density).toInt()

    private fun showMessage(value: String) {
        message?.text = value
    }

    companion object {
        private const val REQUEST_DOCUMENT = 2041
    }
}
