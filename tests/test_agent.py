import asyncio

import pytest

from brain.core.agent import Turn
from brain.core.app import Max
from brain.llm.base import LLMError
from brain.llm.router import Router
from tests.conftest import ScriptedLLM, fake_embed


@pytest.fixture
async def app(cfg):
    a = Max(cfg, with_voice=False)
    a._embed = fake_embed  # type: ignore[method-assign]
    a.memory._embed = fake_embed

    async def no_intents(text):
        return None

    a.parse_intents = no_intents  # keep tests independent of the real desktop
    yield a
    await a.ollama.close()
    a.store.close()


def use(app, *providers):
    app.router = Router(list(providers), [], "smart")


async def run(app, text, confirm=None, platform="linux"):
    events = []

    async def emit(ev):
        events.append(ev)

    async def no(tool, args, summary):
        return False

    cid = app.store.create_conversation()
    out = await app.agent.run(Turn(text=text, conv_id=cid, device="test", platform=platform), emit, confirm or no)
    return out, events, cid


async def test_plain_answer_is_streamed_and_saved(app):
    use(app, ScriptedLLM(["Hello there, friend."]))
    out, events, cid = await run(app, "hi")
    assert out == "Hello there, friend."
    assert "".join(e["text"] for e in events if e["type"] == "delta").strip() == out
    assert [m.role for m in app.store.get_messages(cid)] == ["user", "assistant"]
    assert app.store.get_conversation(cid)["title"] == "hi"


async def test_tool_loop(app):
    """An information tool (its result needs explaining) goes back to the model for the answer."""
    await app.memory.remember("User likes chess")
    llm = ScriptedLLM([{"text": "Checking.", "tools": [("list_memories", {})]}, "You like chess."])
    use(app, llm)
    out, events, cid = await run(app, "what do you know about me")
    assert [e["status"] for e in events if e["type"] == "tool"] == ["running", "done"]
    second = llm.calls[1]["messages"]
    assert second[-1]["role"] == "tool" and "chess" in second[-1]["content"]
    assert out == "Checking.\n\nYou like chess."
    assert app.store.get_messages(cid)[-1].meta["tools"][0]["name"] == "list_memories"


async def test_direct_action_reply_skips_second_llm_call(app):
    """A successful action answers with its own result text: one model call instead of two."""
    llm = ScriptedLLM([{"text": "", "tools": [("remember", {"fact": "User likes chess"})]}, "SHOULD NOT BE USED"])
    use(app, llm)
    out, events, cid = await run(app, "remember I like chess")
    assert app.memory.facts() == ["User likes chess"]
    assert len(llm.calls) == 1
    assert "Remembered" in out and "SHOULD NOT" not in out
    assert app.store.get_messages(cid)[-1].meta["tools"][0]["name"] == "remember"


async def test_compound_request_waits_for_every_action(app):
    """'remember X and remember Y' names two actions: one done after round 1 isn't the end of the turn."""
    llm = ScriptedLLM([{"text": "", "tools": [("remember", {"fact": "User likes chess"})]},
                       {"text": "", "tools": [("remember", {"fact": "User likes tea"})]}])
    use(app, llm)
    out, _, _ = await run(app, "remember I like chess and remember I like tea")
    assert len(llm.calls) == 2
    assert sorted(app.memory.facts()) == ["User likes chess", "User likes tea"]


def test_redundant_open_before_send_is_dropped():
    from brain.core.agent import _drop_redundant_opens
    from brain.llm.base import ToolCall

    calls = [ToolCall("1", "open_app", {"name": "WhatsApp"}),
             ToolCall("2", "send_message", {"contact": "Teja", "text": "hi"})]
    assert [c.name for c in _drop_redundant_opens(calls)] == ["send_message"]
    keep = [ToolCall("1", "open_app", {"name": "Spotify"}), ToolCall("2", "send_message", {"contact": "T", "text": "x"})]
    assert len(_drop_redundant_opens(keep)) == 2


async def test_fallback_to_next_provider(app):
    broken = ScriptedLLM([], name="broken", fail=LLMError("down"))
    use(app, broken, ScriptedLLM(["Backup answer."], name="backup"))
    out, events, _ = await run(app, "hi")
    assert out == "Backup answer."
    assert any(e["type"] == "notice" for e in events)


async def test_all_providers_down(app):
    use(app, ScriptedLLM([], fail=LLMError("down")))
    out, _, cid = await run(app, "hi")
    assert "can't reach any language model" in out
    assert app.store.get_messages(cid)[-1].meta.get("error") is True


async def test_mode_fast_path(app):
    use(app, ScriptedLLM(["should not be called"]))
    out, _, _ = await run(app, "Max, go online")
    assert app.state.mode == "online" and "Online mode" in out
    out, _, _ = await run(app, "go offline")
    assert app.state.mode == "offline"


async def test_online_notice_and_cloud_fallback(app):
    cloud = ScriptedLLM([], name="gemini", fail=LLMError("rate limited"))
    cloud.is_local = False
    app.router = Router([ScriptedLLM(["Local answer."])], [cloud], "always")
    app.state.mode = "online"
    out, events, _ = await run(app, "Explain quantum tunnelling in detail please")
    routes = [e["provider"] for e in events if e["type"] == "route"]
    assert routes == ["gemini", "fake"]  # shown as a small badge, never spoken before the answer
    notices = [e for e in events if e["type"] == "notice"]
    assert any("answering locally" in n["text"] for n in notices) and not any(n.get("speak") for n in notices)
    assert out == "Local answer."


async def test_cancel_saves_partial(app):
    class Slow(ScriptedLLM):
        async def stream(self, messages, tools=None, temperature=0.6):
            from brain.llm.base import LLMEvent

            yield LLMEvent("text", text="Partial ")
            await asyncio.sleep(10)
            yield LLMEvent("done")

    use(app, Slow([]))
    cid = app.store.create_conversation()

    async def emit(ev):
        pass

    async def no(*a):
        return False

    task = asyncio.create_task(app.agent.run(Turn(text="tell me a long story", conv_id=cid, device="t", platform="linux"),
                                             emit, no))
    await asyncio.sleep(0.2)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert app.store.get_messages(cid)[-1].meta.get("interrupted") is True
