package com.max.assistant

import android.webkit.JavascriptInterface
import android.webkit.WebView
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.Executors

/**
 * window.MaxAndroid in the MAX web app. MAX on the laptop sends an action ("open Instagram"), the page passes
 * it here, it runs natively, and the answer goes back with window.MaxBridge.result(id, ok, text).
 */
class Bridge(private val act: MainActivity, private val web: WebView) {
    private val pool = Executors.newSingleThreadExecutor()
    private val actions = Actions(act)

    @JavascriptInterface
    fun caps(): String = JSONArray(
        listOf("open_app", "call", "sms", "whatsapp", "alarm", "timer", "torch", "open_url", "play_music", "media",
               "volume", "ring", "click", "type", "back", "home", "contacts")
    ).toString()

    @JavascriptInterface
    fun perform(id: String, json: String) {
        pool.execute {
            val r = try {
                actions.run(JSONObject(json))
            } catch (e: Exception) {
                Result(false, "The phone app hit an error: ${e.message}")
            }
            reply(id, r)
        }
    }

    @JavascriptInterface
    fun contacts(): String = try { actions.contactsJson() } catch (_: Exception) { "[]" }

    @JavascriptInterface
    fun setup() {
        act.runOnUiThread { act.showSetup() }
    }

    @JavascriptInterface
    fun version(): String = "1.0"

    private fun reply(id: String, r: Result) {
        val js = "window.MaxBridge && window.MaxBridge.result(${JSONObject.quote(id)}, ${r.ok}, ${JSONObject.quote(r.text)})"
        web.post { web.evaluateJavascript(js, null) }
    }
}
