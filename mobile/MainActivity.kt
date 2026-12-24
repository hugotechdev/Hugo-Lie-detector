package PACKAGE

import android.content.ContentValues
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import android.webkit.MimeTypeMap
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel
import java.io.File
import java.io.FileOutputStream
import java.io.IOException
import java.io.OutputStream
import java.util.concurrent.Executors

// Saves a recording among the phone's own files: Downloads, in the folder HUGO Interview.
// The page sends the file in pieces. mobile/prepare.py copies this file into the generated project.
class MainActivity : FlutterActivity() {
    private val worker = Executors.newSingleThreadExecutor()
    private var output: OutputStream? = null
    private var entry: Uri? = null
    private var file: File? = null

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "hugo/files").setMethodCallHandler { call, result ->
            worker.execute {
                try {
                    var place = ""
                    when (call.method) {
                        "begin" -> begin(call.argument<String>("name") ?: "", call.argument<String>("mime") ?: "")
                        "write" -> (output ?: throw IOException("No file is open")).write(call.arguments as ByteArray)
                        "end" -> place = end()
                        "abort" -> abort()
                        else -> throw IOException("Unknown request")
                    }
                    runOnUiThread { result.success(place) }
                } catch (e: Exception) {
                    runOnUiThread { result.error("files", e.message, null) }
                }
            }
        }
    }

    private fun begin(name: String, mime: String) {
        abort()
        if (!Regex("[\\p{L}\\p{N}_-][\\p{L}\\p{N}._-]{0,150}").matches(name)) throw IOException("Invalid file name")
        if (!mime.startsWith("video/") && !mime.startsWith("audio/")) throw IOException("Invalid file type")
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            // Android renames a file when its ending and its type disagree, so the type follows the ending.
            val type = MimeTypeMap.getSingleton().getMimeTypeFromExtension(name.substringAfterLast('.', "")) ?: mime
            val values = ContentValues()
            values.put(MediaStore.MediaColumns.DISPLAY_NAME, name)
            values.put(MediaStore.MediaColumns.MIME_TYPE, type)
            values.put(MediaStore.MediaColumns.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS + "/HUGO Interview")
            values.put(MediaStore.MediaColumns.IS_PENDING, 1)
            val uri = contentResolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values)
                ?: throw IOException("The phone refused the file")
            entry = uri
            output = contentResolver.openOutputStream(uri) ?: throw IOException("The phone refused the file")
        } else {
            // Before Android 10 the shared folder needs a wider permission; the app's own folder does not.
            val folder = getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS) ?: throw IOException("No storage")
            val target = File(folder, name)
            file = target
            output = FileOutputStream(target)
        }
    }

    private fun end(): String {
        (output ?: throw IOException("No file is open")).close()
        output = null
        val uri = entry
        if (uri != null) {
            val values = ContentValues()
            values.put(MediaStore.MediaColumns.IS_PENDING, 0)
            contentResolver.update(uri, values, null, null)
        }
        entry = null
        file = null
        return if (uri != null) "downloads" else "app"
    }

    private fun abort() {
        try {
            output?.close()
        } catch (_: IOException) {
        }
        output = null
        entry?.let { contentResolver.delete(it, null, null) }
        entry = null
        file?.delete()
        file = null
    }

    override fun onDestroy() {
        worker.execute { abort() }
        worker.shutdown()
        super.onDestroy()
    }
}
