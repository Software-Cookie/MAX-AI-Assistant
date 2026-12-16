package com.max.assistant

import android.Manifest
import android.accessibilityservice.AccessibilityService
import android.app.Activity
import android.app.SearchManager
import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.hardware.camera2.CameraCharacteristics
import android.hardware.camera2.CameraManager
import android.media.AudioManager
import android.media.RingtoneManager
import android.net.Uri
import android.os.Build
import android.provider.AlarmClock
import android.provider.ContactsContract
import android.provider.MediaStore
import android.provider.Settings
import android.telephony.SmsManager
import android.view.KeyEvent
import org.json.JSONArray
import org.json.JSONObject
import java.net.URLEncoder
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

data class Result(val ok: Boolean, val text: String)

/** Everything MAX can do on the phone. Runs on a background thread; UI work hops to the main thread. */
class Actions(private val act: Activity) {

    private val a11y get() = MaxAccessibility.instance

    fun run(a: JSONObject): Result {
        val kind = a.optString("kind")
        val target = a.optString("target").trim()
        val text = a.optString("text").trim()
        val number = a.optString("number").trim()
        val cc = a.optString("cc").trim()
        return when (kind) {
            "open_app" -> openApp(target.ifEmpty { text })
            "call" -> call(target, number)
            "sms" -> sms(target, number, text)
            "whatsapp" -> whatsapp(target, number, text, cc)
            "alarm" -> alarm(text.ifEmpty { target })
            "timer" -> timer(text.ifEmpty { target })
            "torch_on", "torch_off", "torch" -> torch(if (kind == "torch") a.optBoolean("on", true) else kind == "torch_on")
            "open_url" -> openUrl(target.ifEmpty { text })
            "play_music" -> playMusic(text.ifEmpty { target })
            "media" -> media(text.ifEmpty { target })
            "volume" -> volume(text.ifEmpty { target })
            "ring" -> ring()
            "click" -> click(text.ifEmpty { target })
            "type" -> type(text.ifEmpty { target })
            "back" -> global(AccessibilityService.GLOBAL_ACTION_BACK, "Went back.")
            "home" -> global(AccessibilityService.GLOBAL_ACTION_HOME, "Home screen.")
            "recents" -> global(AccessibilityService.GLOBAL_ACTION_RECENTS, "Recent apps.")
            "notifications" -> global(AccessibilityService.GLOBAL_ACTION_NOTIFICATIONS, "Notifications open.")
            "lock" -> if (Build.VERSION.SDK_INT >= 28) global(AccessibilityService.GLOBAL_ACTION_LOCK_SCREEN, "Phone locked.")
                      else Result(false, "Locking needs Android 9 or newer.")
            else -> Result(false, "The phone app can't do '$kind' yet.")
        }
    }

    // ---- helpers ---------------------------------------------------------------------
    private fun has(perm: String) = act.checkSelfPermission(perm) == PackageManager.PERMISSION_GRANTED

    private fun start(i: Intent): Boolean {
        i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        val done = CountDownLatch(1)
        var ok = true
        act.runOnUiThread {
            try { act.startActivity(i) } catch (_: ActivityNotFoundException) { ok = false } catch (_: SecurityException) { ok = false }
            done.countDown()
        }
        done.await(3, TimeUnit.SECONDS)
        return ok
    }

    private fun norm(s: String) = s.lowercase().replace(Regex("[^a-z0-9 ]"), " ").replace(Regex("\\s+"), " ").trim()

    // ---- apps --------------------------------------------------------------------------
    private val settingsPages = mapOf(
        "settings" to Settings.ACTION_SETTINGS, "wifi" to Settings.ACTION_WIFI_SETTINGS,
        "wi fi" to Settings.ACTION_WIFI_SETTINGS, "bluetooth" to Settings.ACTION_BLUETOOTH_SETTINGS,
        "battery" to Intent.ACTION_POWER_USAGE_SUMMARY, "display" to Settings.ACTION_DISPLAY_SETTINGS,
        "sound" to Settings.ACTION_SOUND_SETTINGS, "location" to Settings.ACTION_LOCATION_SOURCE_SETTINGS,
        "hotspot" to Settings.ACTION_WIRELESS_SETTINGS, "mobile data" to Settings.ACTION_DATA_ROAMING_SETTINGS,
    )

    fun launchables(): List<Pair<String, Intent>> {
        val pm = act.packageManager
        val q = Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)
        return pm.queryIntentActivities(q, 0).map { ri ->
            val label = ri.loadLabel(pm).toString()
            val i = Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)
                .setClassName(ri.activityInfo.packageName, ri.activityInfo.name)
            label to i
        }
    }

    private fun openApp(name: String): Result {
        if (name.isEmpty()) return Result(false, "Which app?")
        val n = norm(name).removeSuffix(" app").removeSuffix(" settings").trim()
        settingsPages[n]?.let { if (start(Intent(it))) return Result(true, "Opened ${name.trim()}.") }
        val apps = launchables()
        fun score(label: String): Int {
            val l = norm(label)
            return when {
                l == n -> 100
                l.startsWith(n) -> 80
                l.split(" ").any { it == n } -> 70
                l.contains(n) -> 60
                n.contains(l) && l.length >= 3 -> 50
                else -> 0
            }
        }
        val best = apps.maxByOrNull { score(it.first) }
        if (best == null || score(best.first) == 0) {
            return Result(false, "There's no app called $name on this phone.")
        }
        return if (start(best.second)) Result(true, "Opened ${best.first}.") else Result(false, "Couldn't open ${best.first}.")
    }

    // ---- contacts ----------------------------------------------------------------------
    /** The phone's own address book, for MAX's contact list. */
    fun contactsJson(): String {
        if (!has(Manifest.permission.READ_CONTACTS)) return "[]"
        val byName = LinkedHashMap<String, JSONObject>()
        act.contentResolver.query(
            ContactsContract.CommonDataKinds.Phone.CONTENT_URI,
            arrayOf(ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME, ContactsContract.CommonDataKinds.Phone.NUMBER),
            null, null, null
        )?.use { c ->
            while (c.moveToNext()) {
                val name = c.getString(0) ?: continue
                val num = c.getString(1) ?: continue
                val o = byName.getOrPut(name) { JSONObject().put("name", name).put("phones", JSONArray()) }
                o.getJSONArray("phones").put(num)
            }
        }
        return JSONArray(byName.values.toList()).toString()
    }

    private fun lookupNumber(name: String): Pair<String, String>? {
        if (name.isEmpty() || !has(Manifest.permission.READ_CONTACTS)) return null
        val want = norm(name)
        var best: Pair<String, String>? = null
        var bestScore = 0
        act.contentResolver.query(
            ContactsContract.CommonDataKinds.Phone.CONTENT_URI,
            arrayOf(ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME, ContactsContract.CommonDataKinds.Phone.NUMBER),
            null, null, null
        )?.use { c ->
            while (c.moveToNext()) {
                val label = c.getString(0) ?: continue
                val l = norm(label)
                val s = when {
                    l == want -> 100
                    l.startsWith("$want ") -> 80
                    l.split(" ").contains(want) -> 70
                    l.contains(want) -> 50
                    else -> 0
                }
                if (s > bestScore) { bestScore = s; best = label to (c.getString(1) ?: "") }
            }
        }
        return best
    }

    private fun intlDigits(number: String, cc: String): String {
        val d = number.filter { it.isDigit() || it == '+' }
        return when {
            d.startsWith("+") -> d.drop(1)
            d.startsWith("00") -> d.drop(2)
            cc.isNotEmpty() && d.length <= 10 -> cc + d.trimStart('0')
            else -> d
        }
    }

    // ---- calls & messages --------------------------------------------------------------
    private fun resolve(target: String, number: String): Pair<String, String>? {
        if (number.isNotEmpty()) return target.ifEmpty { number } to number
        if (target.any { it.isDigit() } && target.count { it.isDigit() } >= 5) return target to target
        return lookupNumber(target)
    }

    private fun call(target: String, number: String): Result {
        val (who, num) = resolve(target, number) ?: return Result(false, "I couldn't find $target in your phone's contacts.")
        val uri = Uri.parse("tel:" + Uri.encode(num))
        return if (has(Manifest.permission.CALL_PHONE)) {
            if (start(Intent(Intent.ACTION_CALL, uri))) Result(true, "Calling $who.") else Result(false, "Couldn't start the call.")
        } else {
            start(Intent(Intent.ACTION_DIAL, uri))
            Result(true, "Dialer opened for $who; tap Call. (Allow MAX to make calls to skip this.)")
        }
    }

    private fun sms(target: String, number: String, text: String): Result {
        if (text.isEmpty()) return Result(false, "What should the message say?")
        val (who, num) = resolve(target, number) ?: return Result(false, "I couldn't find $target in your phone's contacts.")
        if (!has(Manifest.permission.SEND_SMS)) {
            start(Intent(Intent.ACTION_SENDTO, Uri.parse("smsto:" + Uri.encode(num))).putExtra("sms_body", text))
            return Result(true, "Message ready for $who in Messages; tap Send. (Allow MAX to send SMS to skip this.)")
        }
        return try {
            @Suppress("DEPRECATION")
            val mgr = if (Build.VERSION.SDK_INT >= 31) act.getSystemService(SmsManager::class.java) else SmsManager.getDefault()
            mgr.sendMultipartTextMessage(num, null, mgr.divideMessage(text), null, null)
            Result(true, "Texted $who: \"$text\".")
        } catch (e: Exception) {
            Result(false, "The SMS didn't send: ${e.message}")
        }
    }

    private fun whatsappPackage(): String? {
        val pm = act.packageManager
        return listOf("com.whatsapp", "com.whatsapp.w4b").firstOrNull {
            try { pm.getPackageInfo(it, 0); true } catch (_: PackageManager.NameNotFoundException) { false }
        }
    }

    private fun whatsapp(target: String, number: String, text: String, cc: String): Result {
        if (text.isEmpty()) return Result(false, "What should the message say?")
        val pkg = whatsappPackage() ?: return Result(false, "WhatsApp isn't installed on this phone.")
        val svc = a11y
        val found = resolve(target, number)
        if (found == null) {
            if (svc == null) return Result(false, "$target isn't in your phone's contacts. Turn on MAX in Accessibility settings so I can search WhatsApp for them.")
            start(act.packageManager.getLaunchIntentForPackage(pkg) ?: return Result(false, "Couldn't open WhatsApp."))
            val err = svc.whatsappByName(target, text)
            return if (err == null) Result(true, "Sent \"$text\" to $target on WhatsApp.") else Result(false, err)
        }
        val (who, num) = found
        val digits = intlDigits(num, cc)
        val link = "https://api.whatsapp.com/send?phone=$digits&text=" + URLEncoder.encode(text, "UTF-8").replace("+", "%20")
        if (!start(Intent(Intent.ACTION_VIEW, Uri.parse(link)).setPackage(pkg))) return Result(false, "Couldn't open WhatsApp.")
        if (svc == null) {
            return Result(true, "WhatsApp is open with the message for $who; tap Send. (Turn on MAX in Accessibility settings and I'll press Send myself.)")
        }
        return if (svc.whatsappPressSend()) Result(true, "Sent \"$text\" to $who on WhatsApp.")
        else Result(false, "WhatsApp opened, but I couldn't press Send. Is $who on WhatsApp?")
    }

    // ---- clock -------------------------------------------------------------------------
    private fun alarm(spec: String): Result {
        val m = Regex("(\\d{1,2})[:.](\\d{2})\\s*(.*)").find(spec) ?: return Result(false, "Say the time like 6:30.")
        val h = m.groupValues[1].toInt()
        val min = m.groupValues[2].toInt()
        val label = m.groupValues[3].trim()
        val i = Intent(AlarmClock.ACTION_SET_ALARM)
            .putExtra(AlarmClock.EXTRA_HOUR, h).putExtra(AlarmClock.EXTRA_MINUTES, min)
            .putExtra(AlarmClock.EXTRA_SKIP_UI, true)
        if (label.isNotEmpty()) i.putExtra(AlarmClock.EXTRA_MESSAGE, label)
        return if (start(i)) Result(true, "Alarm set on your phone for %d:%02d.".format(h, min))
        else Result(false, "No clock app on this phone accepts alarms.")
    }

    private fun timer(spec: String): Result {
        val secs = spec.filter { it.isDigit() }.toIntOrNull() ?: return Result(false, "How long?")
        val i = Intent(AlarmClock.ACTION_SET_TIMER).putExtra(AlarmClock.EXTRA_LENGTH, secs)
            .putExtra(AlarmClock.EXTRA_SKIP_UI, true).putExtra(AlarmClock.EXTRA_MESSAGE, "MAX timer")
        val mins = secs / 60
        val what = if (mins > 0) "$mins minute${if (mins == 1) "" else "s"}" else "$secs seconds"
        return if (start(i)) Result(true, "Timer set on your phone for $what.") else Result(false, "No clock app accepts timers.")
    }

    // ---- hardware ----------------------------------------------------------------------
    private fun torch(on: Boolean): Result {
        val cm = act.getSystemService(Context.CAMERA_SERVICE) as CameraManager
        val id = cm.cameraIdList.firstOrNull {
            cm.getCameraCharacteristics(it).get(CameraCharacteristics.FLASH_INFO_AVAILABLE) == true
        } ?: return Result(false, "This phone has no flashlight.")
        return try {
            cm.setTorchMode(id, on)
            Result(true, if (on) "Flashlight on." else "Flashlight off.")
        } catch (e: Exception) {
            Result(false, "The flashlight is busy (is the camera open?).")
        }
    }

    private fun audio() = act.getSystemService(Context.AUDIO_SERVICE) as AudioManager

    private fun media(cmd: String): Result {
        val c = norm(cmd)
        val code = when {
            c.contains("next") || c.contains("skip") -> KeyEvent.KEYCODE_MEDIA_NEXT
            c.contains("prev") || c.contains("back") -> KeyEvent.KEYCODE_MEDIA_PREVIOUS
            c.contains("stop") -> KeyEvent.KEYCODE_MEDIA_STOP
            c.contains("pause") && !c.contains("play") -> KeyEvent.KEYCODE_MEDIA_PAUSE
            c == "play" -> KeyEvent.KEYCODE_MEDIA_PLAY
            else -> KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE
        }
        val am = audio()
        am.dispatchMediaKeyEvent(KeyEvent(KeyEvent.ACTION_DOWN, code))
        am.dispatchMediaKeyEvent(KeyEvent(KeyEvent.ACTION_UP, code))
        return Result(true, "Done.")
    }

    private fun volume(spec: String): Result {
        val am = audio()
        val s = AudioManager.STREAM_MUSIC
        val max = am.getStreamMaxVolume(s)
        val c = norm(spec)
        when {
            c.contains("unmute") -> am.adjustStreamVolume(s, AudioManager.ADJUST_UNMUTE, AudioManager.FLAG_SHOW_UI)
            c.contains("mute") -> am.adjustStreamVolume(s, AudioManager.ADJUST_MUTE, AudioManager.FLAG_SHOW_UI)
            c.contains("up") || c.contains("louder") -> repeat(2) { am.adjustStreamVolume(s, AudioManager.ADJUST_RAISE, AudioManager.FLAG_SHOW_UI) }
            c.contains("down") || c.contains("quieter") -> repeat(2) { am.adjustStreamVolume(s, AudioManager.ADJUST_LOWER, AudioManager.FLAG_SHOW_UI) }
            else -> {
                val pct = c.filter { it.isDigit() }.toIntOrNull()?.coerceIn(0, 100) ?: return Result(false, "Volume to what level?")
                am.setStreamVolume(s, Math.round(max * pct / 100f), AudioManager.FLAG_SHOW_UI)
            }
        }
        val now = Math.round(am.getStreamVolume(s) * 100f / max)
        return Result(true, "Phone volume $now%.")
    }

    private fun ring(): Result {
        val am = audio()
        am.setStreamVolume(AudioManager.STREAM_RING, am.getStreamMaxVolume(AudioManager.STREAM_RING), 0)
        val uri = RingtoneManager.getDefaultUri(RingtoneManager.TYPE_RINGTONE)
        val tone = RingtoneManager.getRingtone(act, uri) ?: return Result(false, "No ringtone set.")
        tone.play()
        Thread { Thread.sleep(15000); tone.stop() }.start()
        return Result(true, "Your phone is ringing for 15 seconds.")
    }

    // ---- links & media -----------------------------------------------------------------
    private fun openUrl(u: String): Result {
        if (u.isEmpty()) return Result(false, "Which link?")
        val url = if (u.contains("://") || u.startsWith("tel:") || u.startsWith("geo:")) u else "https://$u"
        return if (start(Intent(Intent.ACTION_VIEW, Uri.parse(url)))) Result(true, "Opened it on your phone.")
        else Result(false, "Nothing on the phone can open that link.")
    }

    private fun playMusic(q: String): Result {
        if (q.isEmpty()) return media("play")
        val i = Intent(MediaStore.INTENT_ACTION_MEDIA_PLAY_FROM_SEARCH)
            .putExtra(MediaStore.EXTRA_MEDIA_FOCUS, "vnd.android.cursor.item/*")
            .putExtra(SearchManager.QUERY, q)
        if (i.resolveActivity(act.packageManager) != null && start(i)) return Result(true, "Playing $q on your phone.")
        val yt = Uri.parse("https://www.youtube.com/results?search_query=" + Uri.encode(q))
        return if (start(Intent(Intent.ACTION_VIEW, yt))) Result(true, "Opened YouTube results for $q.")
        else Result(false, "No music app on the phone can play that.")
    }

    // ---- other apps' buttons -----------------------------------------------------------
    private fun needA11y(): Result =
        Result(false, "Turn on MAX in the phone's Accessibility settings first (MAX app, Phone setup).")

    private fun click(label: String): Result {
        val s = a11y ?: return needA11y()
        return if (s.clickLabel(label)) Result(true, "Tapped $label.") else Result(false, "No \"$label\" button on the screen.")
    }

    private fun type(text: String): Result {
        val s = a11y ?: return needA11y()
        return if (s.typeText(text)) Result(true, "Typed it.") else Result(false, "There's no text box on the screen.")
    }

    private fun global(action: Int, ok: String): Result {
        val s = a11y ?: return needA11y()
        return if (s.global(action)) Result(true, ok) else Result(false, "The phone didn't allow that.")
    }
}
