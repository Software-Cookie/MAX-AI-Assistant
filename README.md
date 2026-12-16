<div align="center">

<img src=".github/assets/banner.svg" alt="MAX: one voice assistant for your laptop, Android phone and iPad" width="100%">

<br>

[![CI](https://img.shields.io/github/actions/workflow/status/Software-Cookie/MAX-AI-Assistant/ci.yml?branch=main&style=for-the-badge&label=CI&logo=githubactions&logoColor=white)](https://github.com/Software-Cookie/MAX-AI-Assistant/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-1b2140?style=for-the-badge&logo=python&logoColor=FFD43B)
![FastAPI](https://img.shields.io/badge/FastAPI-1b2140?style=for-the-badge&logo=fastapi&logoColor=009688)
![Android](https://img.shields.io/badge/Android-1b2140?style=for-the-badge&logo=android&logoColor=3DDC84)
![Windows](https://img.shields.io/badge/Windows-1b2140?style=for-the-badge&logo=windows11&logoColor=0078D4)
![Tailscale](https://img.shields.io/badge/Tailscale-1b2140?style=for-the-badge&logo=tailscale&logoColor=white)

**[What it does](#what-max-does) · [Set up the laptop](#1-set-up-the-laptop) · [Phone](#3-connect-your-android-phone) · [iPad](#4-connect-your-ipad) · [Use it](#5-talk-to-max) · [Help](#8-if-something-doesnt-work)**

</div>

<br>

MAX is a voice assistant that runs on your Windows laptop. Say "Hey Max", tap the orb on your phone, or
type, and MAX does it: opens apps, sends WhatsApp messages and texts, sets alarms, searches the web, plays
music, controls windows, makes images and answers questions. Your laptop, Android phone and iPad are
connected to the same MAX at the same time, so you can ask from one device and have it happen on another.

- **Fast.** Common commands ("send hi to Teja", "open Chrome", "set a timer for 10 minutes") are understood
  instantly, without asking an AI model. Everything else goes to fast free cloud models (Groq, Gemini,
  OpenRouter) when you're online, with the laptop's own model as the backup.
- **Private.** MAX runs on your laptop. Your phone and iPad reach it over Tailscale, a private network
  only your own devices can join. Offline mode keeps everything on the laptop.

<p align="center"><img src="docs/images/app-chat.png" alt="The MAX app on the laptop: the voice orb in the middle, chat, devices and contacts in the sidebar" width="80%"></p>

## What MAX does

| Say or type | What happens |
|---|---|
| "Send hi to Teja" | Sends "hi" to Teja on WhatsApp, from the laptop |
| "Text mom I'm on my way" | Sends an SMS from your phone |
| "Tell Rahul on WhatsApp from my phone that the meeting moved to 5" | Sends from your phone's WhatsApp |
| "Call mom" | Your phone calls her |
| "Open Spotify and set the volume to 30" | Done on the laptop in about a second |
| "Play Believer on YouTube" / "Search lofi beats on YouTube" | Opens it in your browser |
| "Wake me up at 6:30" / "Set a timer for 10 minutes" | Alarm on your phone's clock, or spoken on the laptop |
| "Remind me to drink water in 20 minutes" | MAX says it out loud when it's time |
| "Open Instagram on my phone" / "Turn on the flashlight" / "Find my phone" | Happens on the phone |
| "Minimize Chrome", "New tab", "Type see you at 5", "Press Ctrl+S" | Controls the laptop's windows and keyboard |
| "What's on my screen?" | MAX looks at the screen and explains it |
| "Make an image of a lighthouse at dusk" | The image appears in **Images** |

The full list is in [docs/USAGE.md](docs/USAGE.md).

---

## 1. Set up the laptop

**You need:** Windows 10 or 11, 8 GB of RAM (16 GB is better), 25 GB of free disk space, and about an hour
for the first download. An NVIDIA graphics card with 4 GB or more makes the offline models fast, but isn't
required when you use the cloud models.

1. Download this project, for example to `D:\MAX-app`:

   ```powershell
   git clone https://github.com/Software-Cookie/MAX-AI-Assistant.git D:\MAX-app
   ```

2. Open PowerShell in that folder (in File Explorer: **File > Open Windows PowerShell**) and run the installer:

   ```powershell
   powershell -ExecutionPolicy Bypass -File setup\install.ps1
   ```

   It installs Python packages, Ollama, ComfyUI, Tailscale and the models that suit your laptop. It also
   adds **MAX** to the Start menu. It's safe to run again if anything stops halfway. Options:
   `-DataDir E:\MAX` (where chats and models are kept, default `D:\MAX`), `-SkipImages`, `-SkipTailscale`.

3. Add free cloud keys so MAX answers quickly. Copy `.env.example` to `.env`, then paste in the keys you
   want. Each one takes a minute to create, and all are free:

   | Key | Where to get it | What it gives MAX |
   |---|---|---|
   | `GROQ_API_KEY` | [console.groq.com/keys](https://console.groq.com/keys) | The fastest answers (most requests use this) |
   | `GEMINI_API_KEY` | [aistudio.google.com/apikey](https://aistudio.google.com/apikey) | Backup answers, and reading screenshots |
   | `OPENROUTER_API_KEY` | [openrouter.ai/keys](https://openrouter.ai/keys) | A second backup |
   | `BRAVE_API_KEY` | [api-dashboard.search.brave.com](https://api-dashboard.search.brave.com) | Searching the internet to answer questions |

4. Open **MAX** from the Start menu. The first start takes up to a minute while the models load. Then tap
   the **Offline** pill at the top once so it says **Online**. MAX remembers this choice.

5. Check everything: `.venv\Scripts\max doctor`. Every line should say OK. A WARN line is an optional
   extra, and each one prints the command that fixes it.

**Start MAX when you log in:**
`powershell -ExecutionPolicy Bypass -File setup\install_windows_app.ps1 -Autostart`. MAX then waits in the
tray. Press **Ctrl+Alt+M** anywhere to talk.

**WhatsApp from the laptop:** install WhatsApp from the Microsoft Store and link it to your phone once.
MAX types and sends the message in that app for you.

## 2. Add your contacts

MAX needs names and numbers to message people. Use any of these:

- **From the phone app** (easiest): open **Contacts** and tap **Sync from this phone**. It syncs again
  once a day.
- **From a file:** export your contacts as a `.vcf` file (Google Contacts: **Export > vCard**), then tap
  **Contacts > Import file**, or run `.venv\Scripts\max contacts import contacts.vcf`.
- **One at a time:** fill in the form at the top of **Contacts** and tap **Save**, or run
  `.venv\Scripts\max contacts add "Teja" +919848012345`.

The **Also called** field gives someone a second name, such as "Amma" for Mom. MAX matches names even
when speech recognition spells them a little differently. If a name could mean two people, MAX asks which
one before sending.

## 3. Connect your Android phone

1. **Join the private network.** Install Tailscale on the phone (Play Store) and sign in with the same
   account as the laptop. Once, in the [Tailscale admin console](https://login.tailscale.com/admin/dns),
   open **DNS** and turn on **MagicDNS** and **HTTPS Certificates**.
2. **Install the MAX app.** On the laptop, open MAX, go to **Devices** and tap **Add device**. Type the
   name `phone`, tap **Create pairing code**, and choose **Android app**. On the phone, open the
   `https://<your laptop>.ts.net/download` address shown under the code in Chrome, and install the app.
   Android asks you to allow installs from Chrome the first time.
3. **Pair it.** Scan the code on the laptop screen with the phone's camera and tap the link. The MAX app
   opens, already connected.
4. **Give it permissions.** The app shows a short checklist. Tap **Allow** for the microphone, contacts,
   calls and SMS. Turn on MAX in **Accessibility** so it can press Send in WhatsApp. Allow it to run in the
   background so it stays connected. Then tap **Open MAX**.

The laptop and phone now share one MAX. Say "open YouTube on my phone" from the laptop, or tap the orb on
the phone and say "minimize Chrome on the laptop".

The app is already built at `dist\MAX-Android.apk`. To rebuild it after changing the code:
`powershell -ExecutionPolicy Bypass -File setup\build_android.ps1`.

## 4. Connect your iPad

1. Install Tailscale on the iPad (App Store) and sign in with the same account.
2. On the laptop: **Devices > Add device**, name it `ipad`, choose **iPad or browser**.
3. Scan the code with the iPad's camera and open the link in Safari. Tap **Share > Add to Home Screen**.
   MAX is now an app icon on the iPad.
4. Optional: make three Apple Shortcuts so MAX can set iPad timers and alarms and send messages. The
   steps are in [docs/SETUP.md](docs/SETUP.md#ipad-shortcuts).

iPadOS doesn't let one app control another, so on the iPad MAX can talk, answer, open apps that have links,
and run your Shortcuts after one tap. It can't listen while the app is closed.

## 5. Talk to MAX

| Where | How |
|---|---|
| Laptop | Say **"Hey Max"** and your request. You have 6 seconds to follow up without "Hey Max". Or press **Ctrl+Alt+M**. |
| Phone and iPad | Tap the orb and speak. Tap again to finish early. |
| Anywhere | Type in the message box. |

The orb shows what MAX is doing and moves with your voice: **indigo** means waiting, **cyan** means
listening, **amber** means working, and **violet** means speaking. To interrupt, say "Hey Max, stop" on
the laptop, or just start talking on the phone. Under each answer MAX shows which model replied.

Actions that can't be undone (deleting files, shutting down, running commands) always ask you to confirm
first. Every action MAX takes is listed under **Activity**.

## 6. Everyday commands

```powershell
.venv\Scripts\max doctor          # check everything (each problem prints its fix)
.venv\Scripts\max app             # open the MAX window (--mini for only the floating orb)
.venv\Scripts\max pair phone      # make a pairing link and QR code in the terminal
.venv\Scripts\max contacts list   # the people MAX can message
.venv\Scripts\max token list      # paired devices (revoke one: max token revoke phone)
.venv\Scripts\max serve           # run MAX without the window
.venv\Scripts\max backup          # back up chats and memory now (also automatic, daily)
```

## 7. How the project is organised

```text
brain/          the assistant itself
  core/         server, sessions, instant command parser, agent, devices
  llm/          cloud models (Groq, Gemini, OpenRouter) and the laptop's Ollama model
  tools/        apps, windows, messaging, phone actions, timers, web, files
  voice/        wake word, speech-to-text (Whisper or Groq), text-to-speech (Kokoro)
  memory/       chats, long-term memory, contacts
  gen/          image generation (ComfyUI, cloud backups)
  workflows/    ComfyUI templates for each image style
apps/
  web/          the MAX app UI that every device uses, with the voice orb
  windows/      the Windows app: window, tray icon, floating orb, Ctrl+Alt+M
  android/      the Android app (Kotlin): runs actions on the phone
setup/          installer, start scripts, Android build, icons, the PDF guide
docs/           setup, usage, architecture, troubleshooting, image models
tests/          automated tests (python -m pytest)
```

How the pieces fit together, and why: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## 8. If something doesn't work

Run `.venv\Scripts\max doctor` first. It names the broken part and how to fix it. Logs are in
`D:\MAX\logs\max.log`. Common problems and fixes: [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md).

More detail: [docs/SETUP.md](docs/SETUP.md) (full setup), [docs/USAGE.md](docs/USAGE.md) (everything you
can say), [docs/IMAGES.md](docs/IMAGES.md) (image models). A printable guide with all of it:
`python setup\make_guide_pdf.py`.

<div align="center">
<br>
<img src=".github/assets/footer.svg" width="100%" alt="">
<sub>Built by <a href="https://github.com/Software-Cookie">Sivaprasad Pearlapaati</a> · <a href="https://sivaprasad.live">sivaprasad.live</a></sub>
</div>
