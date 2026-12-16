"""Groq Whisper (large-v3-turbo) speech-to-text, used for commands in ONLINE mode when voice.cloud_stt is on.

About 0.5-1 s per command and better with names than the local "small" model. Any failure (no key, quota,
network) returns None and the caller falls back to the local model, so it never blocks a command.
"""
from __future__ import annotations

import io
import logging
import time
import wave

import httpx
import numpy as np

log = logging.getLogger("max.stt.cloud")
URL = "https://api.groq.com/openai/v1/audio/transcriptions"


def wav_bytes(audio: np.ndarray, sr: int = 16000) -> bytes:
    pcm = (np.clip(audio, -1, 1) * 32767).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    return buf.getvalue()


class GroqSTT:
    def __init__(self, api_key: str, model: str = "whisper-large-v3-turbo", language: str | None = "en") -> None:
        self.api_key = api_key
        self.model = model
        self.language = language
        self.http = httpx.AsyncClient(timeout=httpx.Timeout(8, connect=4))
        self.blocked_until = 0.0

    async def transcribe(self, audio: np.ndarray, prompt: str | None = None) -> str | None:
        if not self.api_key or time.time() < self.blocked_until or audio.size < 16000 * 0.3:
            return None
        data = {"model": self.model, "response_format": "json", "temperature": "0"}
        if self.language:
            data["language"] = self.language
        if prompt:
            data["prompt"] = prompt[:800]
        t0 = time.perf_counter()
        try:
            r = await self.http.post(URL, headers={"Authorization": f"Bearer {self.api_key}"}, data=data,
                                     files={"file": ("audio.wav", wav_bytes(audio), "audio/wav")})
        except httpx.HTTPError as e:
            log.warning("cloud stt failed: %s", e)
            self.blocked_until = time.time() + 30
            return None
        if r.status_code != 200:
            log.warning("cloud stt HTTP %s: %s", r.status_code, r.text[:160])
            self.blocked_until = time.time() + (600 if r.status_code == 429 else 60)
            return None
        text = str(r.json().get("text", "")).strip()
        log.info("stt groq: %.1fs audio in %.2fs: %r", audio.size / 16000, time.perf_counter() - t0, text[:80])
        return text

    async def close(self) -> None:
        await self.http.aclose()
