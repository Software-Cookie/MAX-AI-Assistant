package com.max.assistant

import android.Manifest
import android.annotation.SuppressLint
import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.PowerManager
import android.provider.Settings
import android.text.InputType
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.webkit.PermissionRequest
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Button
import android.widget.EditText
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import java.net.HttpURLConnection
import java.net.URL

class MainActivity : Activity() {

    private var web: WebView? = null
    private var pendingWebPermission: PermissionRequest? = null

    private val bg = Color.parseColor("#0F1424")
    private val surface = Color.parseColor("#161D31")
    private val accent = Color.parseColor("#958CFF")
    private val ink = Color.parseColor("#E8EBF4")
    private val muted = Color.parseColor("#A1A8BF")

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        readPairLink(intent)
        route()
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        if (readPairLink(intent)) route()
    }

    override fun onResume() {
        super.onResume()
        if (findViewById<View?>(SETUP_ID) != null) showSetup()   // refresh the checklist after Settings
    }

    private fun route() {
        when {
            Prefs.url(this).isEmpty() || Prefs.token(this).isEmpty() -> showPairing()
            !Prefs.setupDone(this) -> showSetup()
            else -> showWeb()
        }
    }

    /** max://pair?url=https://laptop.tailnet.ts.net&token=... (the QR code on the laptop). */
    private fun readPairLink(i: Intent?): Boolean {
        val u = i?.data ?: return false
        if (u.scheme != "max" || u.host != "pair") return false
        val url = u.getQueryParameter("url") ?: return false
        val token = u.getQueryParameter("token") ?: return false
        Prefs.save(this, url, token)
        web = null
        Toast.makeText(this, "Connected to MAX", Toast.LENGTH_SHORT).show()
        return true
    }

    // ---- small view helpers -----------------------------------------------------------
    private fun dp(v: Int) = TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v.toFloat(), resources.displayMetrics).toInt()

    private fun label(s: String, size: Float = 15f, color: Int = ink, bold: Boolean = false) = TextView(this).apply {
        this.text = s
        setTextColor(color)
        setTextSize(TypedValue.COMPLEX_UNIT_SP, size)
        if (bold) typeface = Typeface.create("sans-serif-medium", Typeface.NORMAL)
        setLineSpacing(0f, 1.2f)
    }

    private fun button(s: String, primary: Boolean = true, onClick: () -> Unit) = Button(this).apply {
        this.text = s
        isAllCaps = false
        setTextColor(if (primary) bg else ink)
        setTextSize(TypedValue.COMPLEX_UNIT_SP, 15f)
        background = GradientDrawable().apply {
            cornerRadius = dp(12).toFloat()
            setColor(if (primary) accent else surface)
        }
        setPadding(dp(16), dp(12), dp(16), dp(12))
        setOnClickListener { onClick() }
    }

    private fun field(hint: String, type: Int = InputType.TYPE_CLASS_TEXT) = EditText(this).apply {
        this.hint = hint
        inputType = type
        setTextColor(ink)
        setHintTextColor(muted)
        background = GradientDrawable().apply { cornerRadius = dp(12).toFloat(); setColor(surface) }
        setPadding(dp(14), dp(12), dp(14), dp(12))
    }

    private fun page(): LinearLayout {
        val col = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(24), dp(48), dp(24), dp(32))
            setBackgroundColor(bg)
        }
        val scroll = ScrollView(this).apply { setBackgroundColor(bg); addView(col) }
        setContentView(scroll)
        return col
    }

    private fun LinearLayout.gap(h: Int) = addView(View(context), LinearLayout.LayoutParams(1, dp(h)))
    private fun full() = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT)

    // ---- 1. pairing -------------------------------------------------------------------
    private fun showPairing() {
        web = null
        val col = page()
        col.addView(ImageView(this).apply { setImageResource(R.mipmap.ic_launcher_round) }, LinearLayout.LayoutParams(dp(72), dp(72)))
        col.gap(18)
        col.addView(label("Connect to MAX", 24f, bold = true))
        col.gap(8)
        col.addView(label("On the laptop, open MAX, go to Devices and tap Add device. Choose Android app, then scan " +
                "the code with this phone's camera app and tap the link it shows.", 15f, muted))
        col.gap(26)
        col.addView(label("Or type it in", 14f, muted))
        col.gap(8)
        val url = field("Laptop address, e.g. https://laptop.tail1234.ts.net", InputType.TYPE_TEXT_VARIATION_URI)
        val code = field("Pairing code", InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD)
        col.addView(url, full())
        col.gap(8)
        col.addView(code, full())
        col.gap(14)
        val status = label("", 14f, muted)
        col.addView(button("Connect") {
            var u = url.text.toString().trim()
            var t = code.text.toString().trim()
            // a pasted pairing link "https://host/#token=..." carries both
            Regex("token=([\\w-]+)").find(u)?.let { if (t.isEmpty()) t = it.groupValues[1]; u = u.substringBefore("/#").substringBefore("#") }
            if (u.isNotEmpty() && !u.startsWith("http")) u = "https://$u"
            if (u.isEmpty() || t.isEmpty()) { status.text = "Enter the laptop address and the pairing code."; return@button }
            status.text = "Checking…"
            Thread {
                val err = check(u.trimEnd('/'), t)
                runOnUiThread {
                    if (err == null) { Prefs.save(this, u, t); route() } else status.text = err
                }
            }.start()
        }, full())
        col.gap(10)
        col.addView(status)
    }

    private fun check(url: String, token: String): String? = try {
        val c = URL("$url/api/me").openConnection() as HttpURLConnection
        c.connectTimeout = 6000
        c.readTimeout = 6000
        c.setRequestProperty("Authorization", "Bearer $token")
        when (c.responseCode) {
            200 -> null
            401 -> "That pairing code isn't valid. Make a new one on the laptop."
            else -> "MAX answered with error ${c.responseCode}."
        }
    } catch (e: Exception) {
        "Can't reach $url. Check that MAX is running on the laptop, Tailscale is on for this phone and the laptop, " +
            "and the laptop's Add device window shows no yellow warning (it tells you the one step left)."
    }

    // ---- 2. permissions checklist ---------------------------------------------------------
    private val perms: Array<String>
        get() = buildList {
            add(Manifest.permission.RECORD_AUDIO); add(Manifest.permission.READ_CONTACTS)
            add(Manifest.permission.CALL_PHONE); add(Manifest.permission.SEND_SMS)
            if (Build.VERSION.SDK_INT >= 33) add(Manifest.permission.POST_NOTIFICATIONS)
        }.toTypedArray()

    private fun granted(p: String) = checkSelfPermission(p) == PackageManager.PERMISSION_GRANTED

    fun showSetup() {
        val col = page()
        col.id = SETUP_ID
        col.addView(label("Phone setup", 24f, bold = true))
        col.gap(6)
        col.addView(label("Give MAX what it needs to act on this phone. You can change any of this later in Android settings.", 15f, muted))
        col.gap(20)

        fun row(title: String, detail: String, done: Boolean, action: String, onClick: () -> Unit) {
            val box = LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL
                setPadding(dp(16), dp(14), dp(16), dp(14))
                background = GradientDrawable().apply { cornerRadius = dp(14).toFloat(); setColor(surface) }
            }
            box.addView(label((if (done) "✓  " else "") + title, 16f, if (done) accent else ink, bold = true))
            box.gap(4)
            box.addView(label(detail, 14f, muted))
            if (!done) { box.gap(10); box.addView(button(action, primary = false, onClick = onClick)) }
            col.addView(box, full())
            col.gap(10)
        }

        val allPerms = perms.all { granted(it) }
        row("Microphone, contacts, calls and SMS",
            "To hear you, find people by name, call, and send texts when you ask.",
            allPerms, "Allow") { requestPermissions(perms, 1) }
        val a11y = MaxAccessibility.enabled(this)
        row("Tap buttons for you",
            "Turn on MAX under Accessibility. It lets MAX press Send in WhatsApp and open apps while you're in another app.",
            a11y, "Open Accessibility settings") { startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)) }
        val pm = getSystemService(PowerManager::class.java)
        val battery = pm.isIgnoringBatteryOptimizations(packageName)
        row("Stay connected",
            "Lets MAX keep its connection to the laptop while the screen is off.",
            battery, "Allow") {
            @SuppressLint("BatteryLife")
            val i = Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, Uri.parse("package:$packageName"))
            try { startActivity(i) } catch (_: Exception) { startActivity(Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS)) }
        }
        col.gap(8)
        col.addView(button("Open MAX") { Prefs.markSetupDone(this); showWeb() }, full())
        col.gap(8)
        col.addView(button("Connect to a different laptop", primary = false) { Prefs.clear(this); showPairing() }, full())
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode == 7) {
            val req = pendingWebPermission
            pendingWebPermission = null
            if (req != null) {
                if (granted(Manifest.permission.RECORD_AUDIO)) req.grant(req.resources) else req.deny()
            }
            MaxService.start(this)
            return
        }
        if (findViewById<View?>(SETUP_ID) != null) showSetup()
    }

    // ---- 3. MAX itself ---------------------------------------------------------------------
    @SuppressLint("SetJavaScriptEnabled")
    private fun showWeb() {
        val existing = web
        if (existing != null) { setContentView(existing); return }
        val base = Prefs.url(this)
        val w = WebView(this)
        w.setBackgroundColor(bg)
        w.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            mediaPlaybackRequiresUserGesture = false
            userAgentString = "$userAgentString MAXAndroid/1.0"
        }
        w.webChromeClient = object : WebChromeClient() {
            override fun onPermissionRequest(request: PermissionRequest) {
                runOnUiThread {
                    val wantsMic = request.resources.contains(PermissionRequest.RESOURCE_AUDIO_CAPTURE)
                    if (!wantsMic) { request.deny(); return@runOnUiThread }
                    if (granted(Manifest.permission.RECORD_AUDIO)) request.grant(arrayOf(PermissionRequest.RESOURCE_AUDIO_CAPTURE))
                    else { pendingWebPermission = request; requestPermissions(arrayOf(Manifest.permission.RECORD_AUDIO), 7) }
                }
            }
        }
        w.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView, req: WebResourceRequest): Boolean {
                val u = req.url
                if (u.toString().startsWith(base)) return false
                try { startActivity(Intent(Intent.ACTION_VIEW, u).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) } catch (_: Exception) {}
                return true
            }
        }
        w.addJavascriptInterface(Bridge(this, w), "MaxAndroid")
        w.loadUrl("$base/#token=${Prefs.token(this)}")
        web = w
        setContentView(w)
        MaxService.start(this)
    }

    @Deprecated("Deprecated in Java")
    override fun onBackPressed() {
        val w = web
        if (w != null && w.canGoBack()) w.goBack() else moveTaskToBack(true)   // keep MAX running
    }

    // the page keeps running in the background (no web.onPause()), so commands from the laptop still arrive

    companion object {
        private const val SETUP_ID = 0x4D4158
    }
}
