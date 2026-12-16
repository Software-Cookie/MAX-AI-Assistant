package com.max.assistant

import android.accessibilityservice.AccessibilityService
import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.os.SystemClock
import android.provider.Settings
import android.view.accessibility.AccessibilityEvent
import android.view.accessibility.AccessibilityNodeInfo

/**
 * Lets MAX press buttons in other apps when the user asks: "Send" in WhatsApp, a button by its label,
 * typing into the focused field, Back / Home. It never reads the screen on its own.
 */
class MaxAccessibility : AccessibilityService() {

    companion object {
        @Volatile
        var instance: MaxAccessibility? = null

        fun enabled(c: Context): Boolean {
            val list = Settings.Secure.getString(c.contentResolver, Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES)
                ?: return false
            return list.split(':').any { it.startsWith(c.packageName + "/") }
        }
    }

    override fun onServiceConnected() {
        instance = this
    }

    override fun onUnbind(intent: Intent?): Boolean {
        instance = null
        return super.onUnbind(intent)
    }

    override fun onDestroy() {
        instance = null
        super.onDestroy()
    }

    override fun onAccessibilityEvent(event: AccessibilityEvent?) {}
    override fun onInterrupt() {}

    /** Polls the active window until [find] returns a node, or the time is up. */
    fun waitFor(timeoutMs: Long, find: (AccessibilityNodeInfo) -> AccessibilityNodeInfo?): AccessibilityNodeInfo? {
        val end = SystemClock.uptimeMillis() + timeoutMs
        while (SystemClock.uptimeMillis() < end) {
            val root = rootInActiveWindow
            if (root != null) {
                val n = try { find(root) } catch (_: Exception) { null }
                if (n != null) return n
            }
            Thread.sleep(150)
        }
        return null
    }

    fun byId(root: AccessibilityNodeInfo, id: String): AccessibilityNodeInfo? =
        root.findAccessibilityNodeInfosByViewId(id).firstOrNull { it.isVisibleToUser }

    /** A node whose text or description is [label]: exact match first, then "contains". */
    fun byLabel(root: AccessibilityNodeInfo, label: String): AccessibilityNodeInfo? {
        val hits = root.findAccessibilityNodeInfosByText(label).filter { it.isVisibleToUser }
        fun name(n: AccessibilityNodeInfo) = (n.text ?: n.contentDescription ?: "").toString().trim()
        return hits.firstOrNull { name(it).equals(label, true) } ?: hits.firstOrNull()
    }

    fun click(node: AccessibilityNodeInfo): Boolean {
        var n: AccessibilityNodeInfo? = node
        while (n != null) {
            if (n.isClickable && n.isEnabled) return n.performAction(AccessibilityNodeInfo.ACTION_CLICK)
            n = n.parent
        }
        return false
    }

    fun clickLabel(label: String, timeoutMs: Long = 3000): Boolean {
        val n = waitFor(timeoutMs) { byLabel(it, label) } ?: return false
        return click(n)
    }

    private fun firstEditable(n: AccessibilityNodeInfo?): AccessibilityNodeInfo? {
        if (n == null) return null
        if (n.isEditable && n.isVisibleToUser) return n
        for (i in 0 until n.childCount) {
            val f = firstEditable(n.getChild(i))
            if (f != null) return f
        }
        return null
    }

    fun setText(node: AccessibilityNodeInfo, text: String): Boolean {
        val args = Bundle()
        args.putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, text)
        node.performAction(AccessibilityNodeInfo.ACTION_FOCUS)
        return node.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, args)
    }

    fun typeText(text: String): Boolean {
        val root = rootInActiveWindow ?: return false
        val field = root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT)?.takeIf { it.isEditable } ?: firstEditable(root)
        return field != null && setText(field, text)
    }

    private fun waPackage(root: AccessibilityNodeInfo): String? {
        val pkg = root.packageName?.toString() ?: return null
        return if (pkg.startsWith("com.whatsapp")) pkg else null
    }

    /** WhatsApp is open on a chat with the message typed in: press Send and check that it went. */
    fun whatsappPressSend(timeoutMs: Long = 9000): Boolean {
        val send = waitFor(timeoutMs) { r ->
            val pkg = waPackage(r) ?: return@waitFor null
            byId(r, "$pkg:id/send") ?: r.findAccessibilityNodeInfosByText("Send")
                .firstOrNull { (it.contentDescription ?: "").toString().equals("Send", true) }
        } ?: return false
        if (!click(send)) return false
        // sent when the message box is empty again
        val cleared = waitFor(2500) { r ->
            val pkg = waPackage(r) ?: return@waitFor null
            val entry = byId(r, "$pkg:id/entry")
            if (entry == null || entry.text.isNullOrEmpty() || entry.text.toString() == "Message") entry ?: r else null
        }
        return cleared != null
    }

    /** No number known: search WhatsApp for the name, open the chat, type and send. */
    fun whatsappByName(name: String, text: String): String? {
        val search = waitFor(6000) { r ->
            val pkg = waPackage(r) ?: return@waitFor null
            byId(r, "$pkg:id/menuitem_search") ?: byId(r, "$pkg:id/my_search_bar")
                ?: r.findAccessibilityNodeInfosByText("Search").firstOrNull { it.isVisibleToUser }
        } ?: return "WhatsApp's search button wasn't found."
        click(search)
        val box = waitFor(3000) { r -> firstEditable(r) } ?: return "WhatsApp's search box didn't open."
        setText(box, name)
        Thread.sleep(900)
        val row = waitFor(4000) { r ->
            val pkg = waPackage(r) ?: return@waitFor null
            r.findAccessibilityNodeInfosByViewId("$pkg:id/conversations_row_contact_name")
                .firstOrNull { it.text?.toString()?.contains(name, true) == true }
                ?: r.findAccessibilityNodeInfosByText(name).firstOrNull { it.isVisibleToUser && !it.isEditable }
        } ?: return "No WhatsApp chat called $name."
        click(row)
        val entry = waitFor(4000) { r -> waPackage(r)?.let { byId(r, "$it:id/entry") } }
            ?: return "The chat with $name didn't open."
        setText(entry, text)
        return if (whatsappPressSend(4000)) null else "Typed the message for $name, but couldn't press Send."
    }

    fun global(action: Int): Boolean = performGlobalAction(action)
}
