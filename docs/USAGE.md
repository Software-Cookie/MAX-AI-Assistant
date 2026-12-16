# Using MAX

## Talking to MAX

| Where | How |
|---|---|
| Laptop | Say **"Hey Max"** and your request: "Hey Max, open VS Code and set the volume to 30". After MAX answers you have 6 seconds to follow up without "Hey Max". Or press **Ctrl+Alt+M** anywhere. |
| Phone and iPad | Tap the orb and speak. Tap again to finish early. Turn on **Hands-free** in Settings to listen for "Hey Max" while the app is open. |
| Anywhere | Type in the message box. Turn on **Speak replies** in Settings to hear typed answers too. |

**The orb** in the middle of the app shows what MAX is doing, and grows and ripples with your voice and
with MAX's:

| Colour | Meaning |
|---|---|
| Indigo, breathing slowly | Waiting. Say "Hey Max" or tap it. |
| Cyan | Listening. It moves with your voice. |
| Amber | Working on your request |
| Violet | Speaking. It moves with MAX's voice. |

On the laptop, the floating orb in the corner shows the same thing while the main window is closed.

**Interrupting:** on the phone and iPad, start talking while MAX speaks. On the laptop, say "Hey Max, stop"
(laptop speakers have no echo cancelling, so plain talking doesn't interrupt there).

**Which model answered:** under each answer MAX shows "Answered by groq-120b" (or another cloud model), or
"Answered on this laptop". Common commands are handled instantly and don't use a model at all.

## Messages and calls

MAX needs the person in **Contacts** (see [SETUP.md](SETUP.md#6-contacts)). It matches names even when
speech recognition spells them a little differently.

| Say | What happens |
|---|---|
| "Send hi to Teja" | WhatsApp message from the laptop (the default app) |
| "WhatsApp Teja saying I'll be late" | The same, with the app named |
| "Tell Rahul on WhatsApp that the meeting moved to 5" | "that" separates the name from the message |
| "Send good morning to mom from my phone" | Sent by the phone's WhatsApp |
| "Text mom I'm on my way" | SMS, always from the phone |
| "Message Teja on Telegram see you soon" | Telegram Desktop on the laptop |
| "Call mom" / "Call +91 98480 12345" | The phone makes the call |
| "Send hi to Teja and open Chrome" | A message plus another command |

If a name could mean two people, MAX asks which one. To confirm every message before it's sent, set
`messaging.confirm: always` in `config.yaml`.

## Phone

These need the MAX Android app (see [SETUP.md](SETUP.md#8-the-android-app)). You can say them on any
device: the laptop, the phone or the iPad.

| Say | What happens |
|---|---|
| "Open Instagram on my phone" | Opens the app on the phone |
| "Turn on the flashlight" / "Turn off the torch" | The phone's flashlight |
| "Find my phone" | The phone rings at full volume for 15 seconds |
| "Wake me up at 6:30" / "Set an alarm for 7 am" | An alarm in the phone's clock app (on the laptop if no phone is connected) |
| "Set a timer for 10 minutes on my phone" | A timer in the phone's clock app |
| "Play Believer on my phone" / "Next song on my phone" | Music on the phone |
| "Volume up on my phone" / "Set volume to 40 on my phone" | The phone's media volume |

On the **iPad**, MAX can open apps that have links and run your Shortcuts. "Set a timer for 5 minutes on my
iPad" runs the `Max Timer` shortcut (see [SETUP.md](SETUP.md#ipad-shortcuts)).

## Timers, alarms and reminders

| Say | What happens |
|---|---|
| "Set a timer for 10 minutes" | MAX says "Your timer is done" on the device you asked from |
| "Remind me to drink water in 20 minutes" | MAX says "Reminder: drink water" |
| "Remind me at 5 pm to call dad" | At 5 pm |
| "What timers do I have?" | Lists everything that's running |
| "Cancel the timer" / "Cancel all reminders" | Cancels them |

Timers and reminders survive a restart of MAX.

## Web and music on the laptop

| Say | What happens |
|---|---|
| "Search lofi beats on YouTube" | YouTube search results |
| "Search Amazon for wireless earbuds" | Amazon search (also Flipkart, Wikipedia, GitHub, Reddit, Maps and more) |
| "Google weather in Hyderabad" | A Google search |
| "Play Believer on YouTube" / "Play Arijit Singh on Spotify" | Starts playing it |
| "Open github.com" / "Open YouTube in Edge" | Opens the site, in the browser you name |
| "What's the latest news about the iPhone?" | Online: MAX searches the web, reads the pages and answers with sources |

## The laptop: apps, windows and keyboard

| Say | What happens |
|---|---|
| "Open Spotify" / "Close Notepad" / "Switch to Chrome" | Any installed app |
| "Open Spotify and set the volume to 30" | Several commands in one go, with "and" or "then" |
| "Minimize Chrome" / "Maximize VS Code" / "Show desktop" | Windows |
| "New tab" / "Close tab" / "Reload" / "Full screen" | The browser in front |
| "Type see you at 5" / "Press Ctrl+S" | Types or presses keys in the window in front |
| "Volume up" / "Mute" / "Set brightness to 60" | Sound and screen |
| "Pause" / "Next song" | Media keys |
| "Take a screenshot" / "Lock the laptop" | |
| "Shut down" / "Restart" | Asks you to confirm first |

When you say "on the laptop" from the phone ("minimize Chrome on the laptop"), it happens on the laptop.
Laptop commands always run on the laptop, whichever device you ask from.

## Screen, files and notes

| Say | What happens |
|---|---|
| "What's on my screen?" / "Read my screen, what does this error mean?" | MAX looks at the screen and explains it |
| "Find my resume PDF", then "open the first one" | Searches your files |
| "Make a note: buy milk and eggs" | Saved in `D:\MAX\notes` |
| "Run my morning script" | Runs `scripts\morning.ps1` (only files in `scripts\` can run) |

## Images

| Say | What happens |
|---|---|
| "Make an image of a red fox in snow, watercolour" | Made in the background. MAX says when it's ready. |
| "Generate 4 photoreal images of a lighthouse, 16:9" | Four images, photoreal style, wide |
| "Make it night time" | Edits the last image |

The **Images** tab has every setting: style, shape, how many, laptop or cloud, seed and prompt enhancing.
Details: [IMAGES.md](IMAGES.md).

## Memory

| Say | What happens |
|---|---|
| "Remember that my name is Siva" / "What do you know about me?" / "Forget my name" | Long-term memory |
| "What did we talk about the GPU upgrade?" | Finds earlier chats by topic and date |
| "What did we work on this week?" | Lists recent chats with summaries |

## Modes

Tap the pill at the top, or say "go online" / "go offline". MAX remembers the mode.

- **Online:** fast cloud models answer first (Groq, then Gemini, then OpenRouter), and the laptop's model
  is the backup. MAX can search the internet.
- **Offline:** nothing leaves the laptop.

## Safety

- Every tool has a risk level. Actions that can't be undone (deleting files, which go to the Recycle Bin;
  shutting down; running a command) wait for "yes, confirm" or the **Do it** button. Anything else, or no
  answer within 45 seconds, cancels.
- After MAX reads a web page or the screen, even typing and opening things need your confirmation, so text
  on a website can't take control of the laptop.
- Every action is written to `D:\MAX\logs\audit.jsonl` and shown in the **Activity** tab.

## Command line

```text
max doctor                          check every part; each problem prints its fix
max app [--mini]                    open the MAX window (or only the floating orb)
max serve [--no-voice] [--no-mic]   run MAX without the window
max pair NAME                       pairing link and QR code for a new device
max token list | revoke NAME        paired devices
max contacts list | import FILE | add NAME NUMBER
max chat                            chat with the running MAX in the terminal
max say "text"                      test the voice
max backup                          back up chats and memory now (also automatic, daily)
max probe / max download            hardware and models; fetch missing models
max bench / max bench-images        speed tests
```

## Changing settings

All settings are in `config.yaml`. Restart MAX after editing it. The ones people change most:

- `voice.tts_voice`: MAX's voice (`am_michael`, `am_adam`, `bm_george`, `af_heart`, `hf_alpha` for Hindi).
- `voice.wake_phrases`: what wakes MAX.
- `voice.stt_hints`: words MAX should spell correctly (your contacts are added automatically).
- `voice.cloud_stt: true`: in online mode, Groq transcribes your voice (more accurate with names).
- `messaging.default_app`, `messaging.confirm`, `messaging.default_country_code`.
- `online.providers`: which cloud models are tried, in order.
