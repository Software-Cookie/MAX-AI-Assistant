# Setting up MAX

This guide sets up MAX from scratch: the laptop first, then the Android phone and the iPad. Allow about an
hour for the laptop, most of it downloads, and ten minutes for each other device.

## 1. What you need

| | Minimum | Recommended |
|---|---|---|
| Windows | 10 or 11 with `winget` | Windows 11 |
| Graphics card | none (the cloud models do the thinking) | NVIDIA with 4 GB or more, for fast offline use |
| Memory (RAM) | 8 GB | 16 GB |
| Free disk space | 25 GB | 40 GB on an SSD |
| Android phone | Android 8 or newer | |
| iPad | iPadOS 16 or newer, Safari | |

`setup\hardware_probe.py` picks model sizes for your laptop automatically (see `profiles` in
`config.yaml`).

### How fast it is

Measured on a laptop with a GTX 1650 (4 GB) and 16 GB of RAM:

| | Time |
|---|---|
| Common commands ("send hi to Teja", "open Spotify and set volume to 30") | under 1 s, with no AI model involved |
| Online: question to the first word of the answer (Groq gpt-oss-120b) | about 0.2 to 0.7 s |
| Speech recognition (Whisper small on the graphics card) | about 0.6 s |
| Offline: end of your speech to MAX starts talking | about 2.5 to 3.5 s |
| Offline: reading the screen (vision model on the CPU) | about 35 s |

For the best speed, keep the laptop plugged in and set the Windows power mode to **Best performance**.
On ASUS laptops also set Armoury Crate to **Performance**, because power-saving modes halve the graphics
card's speed.

## 2. Install MAX on the laptop

Open PowerShell in the project folder and run:

```powershell
powershell -ExecutionPolicy Bypass -File setup\install.ps1
# options: -DataDir E:\MAX   -SkipImages   -SkipTailscale   -SkipModels
```

The installer is safe to run again. It:

1. creates `.venv` with Python 3.12 and installs MAX and the Windows app libraries,
2. installs Ollama (the offline AI model runner) and keeps its models in `<DataDir>\models\ollama`,
3. installs ComfyUI with CUDA PyTorch in `<DataDir>\ComfyUI`, for making images,
4. installs Tailscale, the private network your phone and iPad use,
5. downloads the models that fit your laptop (resumable if the download stops),
6. runs `max doctor`,
7. adds **MAX** to the Start menu and the desktop.

Everything personal stays in the data folder (default `D:\MAX`): `data\max.db` (chats, memory,
contacts), `media\` (images, screenshots), `logs\` (including `audit.jsonl`, the list of every action),
`backups\` (daily, the last 14 are kept), `models\` and `notes\`.

## 3. Cloud keys and online mode

MAX has two modes. You switch with the pill at the top of the app, or by saying "go online" or
"go offline". MAX remembers the mode.

- **Online:** every request goes to fast free cloud models first. If one fails, is rate-limited or
  doesn't start answering in time, MAX moves to the next one and skips the failing one for a while. The
  laptop's own model is the last backup.
- **Offline:** nothing leaves the laptop.

Copy `.env.example` to `.env` and add any of these free keys. Restart MAX after editing `.env`.

| Key | Get it at | Used for |
|---|---|---|
| `GROQ_API_KEY` | console.groq.com/keys | First choice: gpt-oss-120b answers in well under a second |
| `GEMINI_API_KEY` | aistudio.google.com/apikey | Second choice, and reading screenshots and photos |
| `OPENROUTER_API_KEY` | openrouter.ai/keys | Further backups (free models) |
| `BRAVE_API_KEY` | api-dashboard.search.brave.com | Searching the internet to answer questions |
| `POLLINATIONS_API_KEY`, `HF_TOKEN` | enter.pollinations.ai, huggingface.co/settings/tokens | Cloud images when the laptop is busy |

The order of the models is in `online.providers` in `config.yaml`. Free model names change from time to
time. If `max doctor` or the log says a model is unknown, change its `model:` line there.

**Better hearing (optional).** With a Groq key you can let the cloud transcribe your voice: set
`voice.cloud_stt: true` in `config.yaml`. In online mode MAX then uses Whisper large-v3-turbo on Groq, which
is more accurate with names and accents than the laptop's small model. If Groq is unreachable, MAX falls
back to the laptop's model by itself.

## 4. Open MAX on the laptop

**The MAX app (recommended).** Open **MAX** from the Start menu. It starts everything it needs (Ollama,
the MAX server) and pairs itself. You get:

- the main window, with chat, devices, contacts, images, memory and activity,
- a **floating orb** in the bottom-right corner that shows when MAX is listening or speaking (drag it
  anywhere; turn it off in the tray menu),
- a **tray icon**: closing the window keeps MAX running there,
- **Ctrl+Alt+M** anywhere on the laptop to talk without saying "Hey Max".

To start MAX in the tray every time you log in:

```powershell
powershell -ExecutionPolicy Bypass -File setup\install_windows_app.ps1 -Autostart   # on
powershell -ExecutionPolicy Bypass -File setup\install_windows_app.ps1 -Remove      # off
```

**Without the app.** `setup\start.ps1` starts Ollama, ComfyUI and MAX together (`-Hidden` runs it
without a window, `-NoMic` turns off "Hey Max"). Then `.venv\Scripts\max token add laptop` prints a link
to open MAX in any browser.

## 5. WhatsApp and messages from the laptop

To send WhatsApp messages from the laptop, install **WhatsApp** from the Microsoft Store and link it to
your phone once (WhatsApp on the phone: **Settings > Linked devices**). MAX then finds the chat, types the
message and presses Send, just as you would. If the contact has a phone number saved in MAX, MAX opens the
chat by number, which is the most reliable way.

Telegram Desktop works the same way. Texts (SMS) and calls always go through the Android phone.

Settings in `config.yaml` under `messaging:`:

- `default_app: whatsapp`: the app used when you don't name one.
- `confirm: ambiguous`: ask before sending only when a name could mean two people. Use `always` to
  confirm every message, or `never`.
- `default_country_code: "91"`: added to 10-digit numbers.

## 6. Contacts

MAX needs names and numbers to message people:

- **Sync from the phone:** in the Android app, open **Contacts** and tap **Sync from this phone**. It
  syncs again once a day by itself.
- **Import a file:** export a `.vcf` file (Google Contacts: **Export > vCard**; iPhone: share a contact
  list), or a `.csv` file with name and phone columns. Then use **Contacts > Import file**, or:
  `.venv\Scripts\max contacts import D:\Downloads\contacts.vcf`.
- **Add one person:** the form at the top of **Contacts**, or
  `.venv\Scripts\max contacts add "Teja Sai" +919848012345`.

The names you save are also given to the speech recognizer, so it spells them correctly more often.

## 7. The private network for your phone and iPad

MAX only listens on the laptop itself (`127.0.0.1`). Your phone and iPad reach it through Tailscale,
which builds a private, encrypted network between your own devices. Nothing is opened to the internet,
so never use `tailscale funnel`. Tailscale also gives MAX an HTTPS address, which phones need before
they let a web page use the microphone.

1. Install Tailscale on the laptop (the installer did this), the phone (Play Store) and the iPad (App
   Store). Sign in with the same account on all three.
2. Once, in the Tailscale admin console (login.tailscale.com/admin/dns): turn on **MagicDNS** and
   **HTTPS Certificates**.
3. When you add a device in MAX, MAX turns on the private HTTPS address for you (it runs
   `tailscale serve --bg 8765`).
4. The first time, Tailscale asks you to allow this. The Add device window then shows a yellow box with
   a `login.tailscale.com/f/serve...` link. Open it on the laptop, sign in, click **Enable**, then click
   **Create code** in MAX again. The yellow box should be gone. You only do this once.

Your laptop's MAX address looks like `https://laptop-name.tail1234.ts.net`. `tailscale serve status`
shows it.

## 8. The Android app

The Android app is MAX's screen on your phone, and it also lets MAX act on the phone: send WhatsApp
messages and texts, make calls, set alarms and timers, open apps, play music, turn on the flashlight,
and ring the phone when you've lost it.

**Install and pair:**

1. In MAX on the laptop, open **Devices**, tap **Add device**, type `phone`, tap **Create pairing code**
   and choose **Android app**.
2. On the phone, open the `https://…ts.net/download` address shown under the code in Chrome, tap
   **Download MAX for Android** and install it. The first time, Android asks you to allow installs from Chrome.
3. Scan the code on the laptop with the phone's camera and tap the link. The MAX app opens, connected.
   Or type the laptop address into the app and paste the pairing link from the laptop's **Copy** button.
4. Follow the checklist in the app:
   - **Microphone, contacts, calls and SMS:** tap **Allow**.
   - **Tap buttons for you:** opens Accessibility settings. Find **MAX** under installed apps and turn it
     on. MAX uses this only to press Send in WhatsApp and to open apps while you're in another app.
   - **Stay connected:** tap **Allow** so Android doesn't cut MAX's connection when the screen is off.
5. Tap **Open MAX**. A notification, "MAX is connected", shows that the phone is ready for commands from
   any device.

You can come back to the checklist later from **Settings > Phone permissions** in the app.

**Rebuild the app** after changing its code (needs a JDK 17+ and the Android SDK, for example from Android
Studio):

```powershell
powershell -ExecutionPolicy Bypass -File setup\build_android.ps1
powershell -ExecutionPolicy Bypass -File setup\build_android.ps1 -Sdk D:\Android\Sdk   # SDK elsewhere
```

The result is `dist\MAX-Android.apk`, which the laptop serves at `/download`.

## 9. The iPad

1. In MAX on the laptop, open **Devices**, tap **Add device**, type `ipad`, tap **Create pairing code** and
   choose **iPad or browser**.
2. Scan the code with the iPad's camera and open the link in Safari.
3. Tap **Share > Add to Home Screen**. Open MAX from the new icon from now on.
4. Tap the orb once and allow the microphone.

### iPad Shortcuts

iPadOS doesn't let one app control another. Instead, MAX sends iPad actions to Apple Shortcuts that you
make once. When MAX needs one, it shows a button on the iPad, and one tap runs it. Make these in the
**Shortcuts** app, using exactly these names:

| Shortcut name | What MAX sends it | Actions to add in the shortcut |
|---|---|---|
| `Max Timer` | the length in seconds, e.g. `600` | **Start Timer** for *Shortcut Input* seconds |
| `Max Alarm` | the time and a label, e.g. `06:30 gym` | **Split Text** *Shortcut Input* by **Spaces**, **Get First Item from List**, then **Create Alarm** at *Item from List* |
| `Max Message` | the name and the message, e.g. `Teja\|on my way` | **Split Text** by custom `\|`, **Get First Item** (the name) and **Get Last Item** (the message), then **Send Message** (or WhatsApp's **Send Message**) to the name with the message |

In each shortcut, open the details (the **i** button) and turn on **Receive text input** (on older iPadOS
versions: **Show in Share Sheet** with type **Text**).

You can run any other shortcut too: "run my Focus shortcut" runs the shortcut named "Focus".

**What the iPad can't do:** read or control other apps, change the system volume or brightness, or listen
for "Hey Max" while the MAX app is closed or the screen is off. Hands-free mode works while MAX is open on
screen. On the iPad, MAX opens apps that have links (YouTube, Spotify, Maps, Music, Notes, Calendar and
others).

## 10. A custom "Hey Max" model (optional)

By default a tiny Whisper model listens for "Hey Max", and needs no training. For a dedicated wake word
model that uses less CPU, train one with openWakeWord's training notebook
(github.com/dscripka/openWakeWord, **Training New Models**), then:

```powershell
.venv\Scripts\pip install openwakeword
```

and set `voice.openwakeword_model: D:/MAX/models/hey_max.onnx` in `config.yaml`.

## 11. Moving to a new laptop

1. Run the installer on the new laptop.
2. Stop MAX on both, then copy `D:\MAX\data` (and, if you want them, `media`, `notes` and `backups`).
3. Copy `.env` and `config.yaml`.
4. Run `max doctor`. Phones and the iPad need a new pairing code, because the laptop's Tailscale address
   changes.

To restore a backup instead: stop MAX and copy `backups\max_<date>.db` over `data\max.db`.
