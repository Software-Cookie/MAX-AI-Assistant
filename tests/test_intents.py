from brain.core.intents import parse

APPS = {"vs code", "notepad", "spotify", "calculator"}
WINDOWS = {"notepad", "chrome"}


def p(text):
    return parse(text, lambda n: n.lower() in APPS, lambda n: n.lower() in WINDOWS)


def tools(text):
    r = p(text)
    return None if r is None else [(i.tool, i.args) for i in r]


def test_spec_example():
    assert tools("Hey Max, open VS Code and set volume to 30") == [
        ("open_app", {"name": "VS Code"}), ("set_volume", {"level": 30})]


def test_volume_forms():
    assert tools("turn the volume down") == [("set_volume", {"change": -10})]
    assert tools("volume up by 20") == [("set_volume", {"change": 20})]
    assert tools("set the volume to 45%") == [("set_volume", {"level": 45})]
    assert tools("mute") == [("set_volume", {"mute": True})]
    assert tools("unmute the sound") == [("set_volume", {"mute": False})]


def test_media_power_screen():
    assert tools("play music") == [("media_control", {"action": "play_pause"})]
    assert tools("next song") == [("media_control", {"action": "next"})]
    assert tools("take a screenshot") == [("take_screenshot", {})]
    assert tools("lock the laptop") == [("power", {"action": "lock"})]
    assert tools("shut down the computer") == [("power", {"action": "shutdown"})]
    assert tools("go online") == [("set_mode", {"mode": "online"})]


def test_close_and_switch():
    assert tools("close notepad") == [("close_app", {"name": "notepad"})]
    assert tools("close all notepad windows") == [("close_app", {"name": "notepad", "all_windows": True})]
    assert tools("switch to chrome") == [("switch_window", {"name": "chrome"})]


def test_files_and_notes():
    assert tools("find my zebra budget file") == [("find_file", {"name": "zebra budget"})]
    assert tools("where is my tax return pdf") == [("find_file", {"name": "tax return pdf"})]
    assert tools("Make a note titled Shopping: buy milk and eggs") == [
        ("create_note", {"title": "Shopping", "text": "buy milk and eggs"})]
    assert tools("take a note: call the bank tomorrow") == [
        ("create_note", {"title": "call the bank tomorrow", "text": "call the bank tomorrow"})]


def test_screen_questions_go_to_vision():
    assert tools("Read my screen and tell me which app is in front.")[0][0] == "read_screen"
    assert tools("What does this error on my screen mean?")[0][0] == "read_screen"
    assert tools("take a screenshot of my screen") == [("take_screenshot", {})]
    assert p("make my screen brighter") is None


def test_unknown_things_fall_back_to_llm():
    assert p("open the pod bay doors") is None          # no such app
    assert p("close the door") is None                  # no such window
    assert p("start the timer app thing please now") is None
    assert p("open my documents folder") is None        # files go to the LLM
    assert p("what is the volume?") is None             # questions go to the LLM
    assert p("open notepad and write a poem") is None   # one unknown clause -> whole request to LLM
    assert p("explain how volume knobs work") is None


CONTACTS = {"teja", "mom", "teja sai", "sai"}


def m(text):
    r = parse(text, lambda n: n.lower() in APPS, lambda n: n.lower() in WINDOWS, lambda n: n.lower() in CONTACTS)
    return None if r is None else [(i.tool, i.args) for i in r]


def test_messages_need_no_llm():
    assert m("send hi to Teja") == [("send_message", {"contact": "Teja", "text": "hi"})]
    assert m("Hey Max, send a whatsapp message to Teja saying hello") == [
        ("send_message", {"contact": "Teja", "text": "hello", "app": "whatsapp"})]
    assert m("open whatsapp and tell Teja I'll be late") == [
        ("send_message", {"contact": "Teja", "text": "I'll be late", "app": "whatsapp"})]
    assert m("text mom I'm on the way") == [("send_message", {"contact": "mom", "text": "I'm on the way", "app": "sms"})]
    assert m("tell Teja Sai I'm coming") == [("send_message", {"contact": "Teja Sai", "text": "I'm coming"})]
    assert m("send I'm going to college to Teja") == [
        ("send_message", {"contact": "Teja", "text": "I'm going to college"})]
    assert m("send good night to Sai on telegram from my phone") == [
        ("send_message", {"contact": "Sai", "text": "good night", "app": "telegram", "device": "phone"})]
    assert m("send hi to Teja and open notepad") == [
        ("send_message", {"contact": "Teja", "text": "hi"}), ("open_app", {"name": "notepad"})]
    assert m("tell Teja on WhatsApp that the meeting moved to 5") == [
        ("send_message", {"contact": "Teja", "text": "the meeting moved to 5", "app": "whatsapp"})]
    assert m("tell mom on whatsapp the keys are with me") == [
        ("send_message", {"contact": "mom", "text": "the keys are with me", "app": "whatsapp"})]
    assert m("message Teja saying the cab is here") == [("send_message", {"contact": "Teja", "text": "the cab is here"})]
    assert m("tell Teja on WhatsApp from my phone that I'm late") == [
        ("send_message", {"contact": "Teja", "text": "I'm late", "app": "whatsapp", "device": "phone"})]
    assert m("text mom I'm in whatsapp group now") == [
        ("send_message", {"contact": "mom", "text": "I'm in whatsapp group now", "app": "sms"})]


def test_not_messages():
    for text in ("tell me a joke", "tell me about black holes", "tell Ravi hello", "send this file to Teja",
                 "send the report to Teja", "tell him I'm busy", "whatsapp ravi", "tell mom on whatsapp the file"):
        assert m(text) is None, text


def test_web_media_phone_window():
    assert m("play lofi hip hop on youtube") == [("play_media", {"query": "lofi hip hop", "service": "youtube"})]
    assert m("play believer by imagine dragons") == [("play_media", {"query": "believer by imagine dragons"})]
    assert m("play music") == [("media_control", {"action": "play_pause"})]
    assert m("minimize chrome on the laptop") == [("window_control", {"action": "minimize", "name": "chrome"})]
    for text, action in (("new tab", "new_tab"), ("open a new tab", "new_tab"), ("close tab", "close_tab"),
                         ("close this tab", "close_tab")):
        assert m(text) == [("window_control", {"action": action})], text
    assert m("search amazon for wireless earbuds") == [
        ("search_site", {"site": "amazon", "query": "wireless earbuds"})]
    assert m("search for cheap flights on google in chrome") == [
        ("search_site", {"site": "google", "query": "cheap flights", "browser": "chrome"})]
    assert m("google weather in hyderabad") == [("web_search", {"query": "weather in hyderabad"})]
    assert m("open youtube in chrome") == [("open_url", {"url": "https://www.youtube.com", "browser": "chrome"})]
    assert m("open instagram on my phone") == [
        ("phone_action", {"action": "open_app", "target": "instagram", "device": "phone"})]
    assert m("call mom") == [("phone_action", {"action": "call", "target": "mom", "device": "phone"})]
    assert m("set a timer for 10 minutes") == [("set_timer", {"seconds": 600})]
    assert m("start a timer for 5 minutes") == [("set_timer", {"seconds": 300})]
    assert m("set an alarm for 6:30 pm") == [("set_alarm", {"time_of_day": "18:30"})]
    assert m("remind me to call mom in 20 minutes") == [("remind_me", {"text": "call mom", "in_minutes": 20})]
    assert m("cancel the timer") == [("cancel_timer", {"which": "timer"})]
    assert m("turn on the flashlight") == [("phone_action", {"action": "torch_on", "device": "phone"})]
    assert m("minimize this") == [("window_control", {"action": "minimize"})]
    assert m("show desktop") == [("window_control", {"action": "show_desktop"})]
    assert m("type hello world and press enter") == [
        ("type_text", {"text": "hello world"}), ("hotkey", {"keys": "enter"})]
    assert m("press ctrl + s") == [("hotkey", {"keys": "ctrl+s"})]


def test_phone_versions_of_laptop_commands():
    assert m("set a timer for 10 minutes on my phone") == [("set_timer", {"seconds": 600, "device": "phone"})]
    assert m("set a timer for 5 minutes on my ipad") == [("set_timer", {"seconds": 300, "device": "ipad"})]
    assert m("wake me up at 6:30 on my phone") == [("set_alarm", {"time_of_day": "06:30", "device": "phone"})]
    assert m("play believer on my phone") == [
        ("phone_action", {"action": "play_music", "text": "believer", "device": "phone"})]
    assert m("next song on my phone") == [("phone_action", {"action": "media", "text": "next", "device": "phone"})]
    assert m("volume up on my phone") == [("phone_action", {"action": "volume", "text": "up", "device": "phone"})]
    assert m("set volume to 40 on my phone") == [("phone_action", {"action": "volume", "text": "40", "device": "phone"})]
    assert m("send hi to Teja on my phone") == [("send_message", {"contact": "Teja", "text": "hi", "device": "phone"})]
    assert m("text Teja on my phone I'm here") == [
        ("send_message", {"contact": "Teja", "text": "I'm here", "app": "sms", "device": "phone"})]
    assert m("search the file on my phone") is None


def test_timed_reminders_and_websites():
    assert m("remind me at 5 pm to call dad") == [("remind_me", {"text": "call dad", "at": "5 pm"})]
    assert m("remind me to call dad at 5:30 pm") == [("remind_me", {"text": "call dad", "at": "5:30 pm"})]
    assert m("open github.com") == [("open_url", {"url": "https://github.com"})]
    assert m("go to wikipedia.org") == [("open_url", {"url": "https://wikipedia.org"})]
