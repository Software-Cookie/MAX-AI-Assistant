package com.max.assistant

import android.content.Context

/** Where MAX runs (the laptop's address) and this phone's device token. Stored only on this phone. */
object Prefs {
    private fun p(c: Context) = c.getSharedPreferences("max", Context.MODE_PRIVATE)

    fun url(c: Context): String = p(c).getString("url", "") ?: ""
    fun token(c: Context): String = p(c).getString("token", "") ?: ""
    fun setupDone(c: Context): Boolean = p(c).getBoolean("setup_done", false)

    fun save(c: Context, url: String, token: String) {
        p(c).edit().putString("url", url.trimEnd('/')).putString("token", token).apply()
    }

    fun markSetupDone(c: Context) = p(c).edit().putBoolean("setup_done", true).apply()

    fun clear(c: Context) = p(c).edit().clear().apply()
}
