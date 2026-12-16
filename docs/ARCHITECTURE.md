# How MAX works

This document explains how MAX is built and why. It covers the problems the current design fixes, the
parts and how a request moves through them, and how the three devices stay connected.

## The problems this design fixes

| Problem | Cause | Fix |
|---|---|---|
| "Send hi to Teja" did nothing | MAX had no messaging tool and no contacts | A contacts book (fuzzy and sound-alike name matching), a `send_message` tool that sends through WhatsApp Desktop on the laptop or through the phone app, and an instant parser that understands message phrasing |
| "Open WhatsApp" worked, but nothing after it | The small offline model often stopped after the first step | Common commands skip the model completely. Multi-step requests go to large cloud models that finish the job. |
| Slow, inaccurate answers | Short requests stayed on the small laptop model | Online mode sends every request to fast cloud models first (Groq, Gemini, OpenRouter) and keeps the laptop model as the backup |
| MAX reacted to its own voice | The laptop mic heard MAX's speakers | An echo filter drops anything that matches what MAX just said, plus a short pause after MAX stops speaking |
| No real phone control | The phone only had a web page | A native Android app that runs actions on the phone and reports back |
| Hard to see what MAX was doing | No clear listening or speaking state | A voice-reactive orb on every device and a floating orb on the laptop |

## The parts

```text
          Laptop (Windows)                                  Your other devices
 ┌─────────────────────────────────────────┐
 │  MAX Windows app (window, tray, orb)     │         ┌──────────────────────────┐
 │        │ WebSocket                       │         │ Android app (Kotlin)     │
 │        ▼                                 │  HTTPS  │  WebView with the MAX UI │
 │  MAX server  127.0.0.1:8765  ◄───────────┼─────────┤  + native actions bridge │
 │   ├ sessions (one per device)            │Tailscale│  + accessibility service │
 │   ├ voice: wake word, VAD, Whisper,      │  serve  └──────────────────────────┘
 │   │        Kokoro, echo filter           │         ┌──────────────────────────┐
 │   ├ instant intent parser                ◄─────────┤ iPad: the MAX web app    │
 │   ├ agent ── model router ── cloud pool  │         │  + Apple Shortcuts       │
 │   │                       └─ Ollama      │         └──────────────────────────┘
 │   ├ tools: apps, windows, messaging,     │
 │   │        timers, web, files, images    │
 │   └ memory: chats, facts, contacts       │
 │  Ollama · ComfyUI · WhatsApp Desktop     │
 └─────────────────────────────────────────┘
```

| Part | Where | What it does |
|---|---|---|
| Server | `brain/core/server.py` | FastAPI app: the web UI, a WebSocket per device, device pairing, contacts API, the `/download` page for the phone app |
| Sessions | `brain/core/session.py` | One per connected device: audio in, voice activity, wake word, speech-to-text, echo filter, speaking, voice levels for the orb |
| Instant parser | `brain/core/intents.py` | Turns common requests into tool calls with regular expressions, with no model involved |
| Agent | `brain/core/agent.py` | Everything else: gives a model the request plus the relevant tools, runs the tools it picks, and streams the answer |
| Model router | `brain/llm/router.py`, `openai_compat.py`, `ollama.py` | Chooses the model: the cloud pool in order, then the laptop's Ollama model |
| Tools | `brain/tools/` | Each tool has a description, a risk level and the operating systems it runs on (`registry.py`) |
| Contacts | `brain/memory/contacts.py` | SQLite table with names, numbers, nicknames; fuzzy and sound-alike matching; vCard and CSV import |
| Timers | `brain/tools/reminders.py` | Timers, alarms and reminders, saved to disk so they survive a restart |
| Web UI | `apps/web/` | One app for every device: chat, the orb (`orb.js`), devices, contacts, images, memory, activity |
| Windows app | `apps/windows/max_app.py` | pywebview window, tray icon, floating orb window, Ctrl+Alt+M hotkey; starts the server if it isn't running |
| Android app | `apps/android/` | WebView with the web UI, plus a JavaScript bridge to native actions, an accessibility service and a foreground service |

## How a request is handled

1. **Hearing.** On the laptop, the session listens for "Hey Max" (a tiny Whisper model, or openWakeWord).
   On the phone and iPad, tapping the orb starts listening. Silero VAD decides when you've stopped talking.
2. **Transcribing.** Whisper turns the audio into text: locally on the graphics card, or on Groq's
   whisper-large-v3-turbo when `voice.cloud_stt` is on and MAX is online. Contact names and
   `voice.stt_hints` are given to Whisper as hints so it spells them correctly.
3. **Echo check.** If the text matches something MAX said in the last few seconds, it's dropped.
4. **Instant parser.** `intents.parse()` tries to understand the request without a model: messages,
   calls, apps, windows, keys, volume, media, timers, alarms, reminders, web searches, websites, phone
   actions, notes and screenshots. Requests joined with "and" or "then" become several tool calls. If every
   part is understood, the tools run straight away. This takes a few milliseconds.
5. **Agent.** Anything else goes to the agent. In online mode it tries the cloud models in the order of
   `online.providers` and gives them only the tools that look relevant (`TOOL_GROUPS` and `GROUP_HINTS` in
   `registry.py`), which keeps requests small and fast. A model that fails, is rate-limited or doesn't start
   answering within 12 seconds is skipped for a while (a "cooldown"), and the next one answers. The laptop's
   Ollama model is the last backup and always gets the full tool list.
6. **Direct replies.** When a tool's result already says everything ("Sent 'hi' to Teja on WhatsApp."),
   MAX speaks it without asking the model to rephrase it, which saves a second round trip.
7. **Speaking.** Kokoro speaks the answer sentence by sentence while the rest is still being written. The
   app shows which model answered.

## Three devices, one MAX

Every device opens a WebSocket to the laptop and says what it is (`hello`: Windows app, Android app, iPad
web app or browser) and what it can do (`caps`). The server keeps a list of connected devices (the hub) and
tells every device when one joins or leaves, which is how the **Devices** view stays live.

**Running something on another device.** When a tool needs the phone (a call, an SMS, a phone alarm), it
asks the hub for the right device. "Phone" means the Android app if it's connected. The server then sends
that device a `client_action` with an id. The Android app runs it natively and answers with a
`client_result` for that id, with success or failure and a sentence to say. The tool waits up to about 25
seconds, then reports what actually happened. So when MAX says "Sent", the phone has confirmed it.

**The Android app** (`apps/android`, Kotlin, no extra libraries):

- `MainActivity` shows pairing, the permission checklist, and then the MAX web UI in a WebView.
- `Bridge` is what the web UI calls (`window.MaxAndroid`): `caps`, `perform(id, action)`, `contacts`,
  `setup`. Actions run on a background thread and answer through `window.MaxBridge.result`.
- `Actions` does the work: opening apps by name, calls, SMS, WhatsApp (an `api.whatsapp.com/send` link to
  the right chat, then the accessibility service presses Send), alarms and timers through the clock app,
  the flashlight, music search, media keys, volume, ringing, and back, home and recents.
- `MaxAccessibility` finds and clicks buttons in other apps. It's used only for the steps Android has no
  other way to do.
- `MaxService` is a foreground service that keeps the connection alive while the screen is off.

**The iPad** runs the same web UI as a home-screen app. iPadOS doesn't allow one app to control another,
so iPad actions are Apple Shortcuts links (`shortcuts://run-shortcut?name=Max Timer&input=text&text=600`)
shown as a button that you tap once.

**Pairing.** **Add device** creates a device token, and only its SHA-256 hash is stored. MAX shows it as a
QR code: a `max://pair` link for the Android app, or a web link for the iPad. MAX also makes sure Tailscale
is forwarding the private HTTPS address to it (`tailscale serve`).

## Speed

- Common commands never wait for a model: the parser and the tool run in well under a second.
- Cloud first: Groq's gpt-oss-120b usually starts answering in 0.2 to 0.7 seconds.
- Cloud models get only the relevant tools, so prompts stay short.
- Answers are spoken sentence by sentence while the rest is still being written.
- Successful actions are reported directly, without a second model call.
- The laptop model is kept loaded (`keep_alive`) and pre-warmed after start-up and after image jobs.
- Images run in a separate process (ComfyUI) that stops after a few idle minutes to free the graphics card.

## Security

- The server listens only on `127.0.0.1`. Other devices come in through Tailscale serve, which is private
  to your own Tailscale network. Never use `tailscale funnel`.
- Every device needs its own token. Tokens are stored as SHA-256 hashes, can be revoked one by one, and the
  WebSocket rejects other websites (origin check). The web UI allows only its own scripts
  (`script-src 'self'`).
- Every tool has a risk level. Risky actions need confirmation, and after MAX reads a web page or the
  screen, even ordinary actions need confirmation, so instructions hidden in a page can't take over.
- Every action is logged to `logs\audit.jsonl` and shown under **Activity**.
- API keys stay in `.env` on the laptop and are sent only to their own provider. In offline mode nothing
  leaves the laptop.

## Known limits

- **WhatsApp Desktop changes.** Sending from the laptop clicks through WhatsApp's own window. A big
  WhatsApp update can move its buttons. MAX then says it couldn't confirm the message was sent, rather
  than claiming it was. A saved number makes this most reliable.
- **Free cloud limits.** Free plans have daily and per-minute limits. MAX moves to the next provider, then
  to the laptop's model, so it keeps working, just more slowly.
- **The phone mic needs HTTPS.** Phones only allow the microphone on secure pages, so the phone and iPad
  need the Tailscale HTTPS address. Typing and phone actions work either way.
- **Android background limits.** Some phone brands stop background apps aggressively. MAX needs the
  battery setting **No restrictions** on those phones.
- **iPadOS.** No control of other apps, and no listening while MAX isn't on screen. A native iPad app
  wouldn't change this, and it would need a Mac with Xcode to build.

## Tests

`python -m pytest` runs the automated tests in `tests/`: the instant parser (many phrasings per
command), messaging and contacts, timers, the model router and its fallbacks, the server and pairing,
security rules (every API route needs a token, other websites are rejected), images and memory. The Android
app is checked by `setup\build_android.ps1` (a full compile) and Android lint.
