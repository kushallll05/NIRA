"""Offline wake-word detection and standby-to-active voice session state machine."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import re
import time
from typing import Any, Callable

import numpy as np

from core.events.event import NiraEvent
from core.events.types import (
    LISTENING_STARTED,
    LISTENING_STOPPED,
    WAKE_WORD_DETECTED,
)


DEFAULT_WAKE_PHRASES = ("hey nira", "ok nira", "okay nira", "hi nira")
DEFAULT_WAKE_VARIANTS = ("hey nera", "hey neera", "a nira", "hey mira")
DEFAULT_SLEEP_PHRASES = (
    "stop listening",
    "go to sleep",
    "enter standby",
    "nira sleep",
    "stop voice",
)


@dataclass
class WakeDetectionResult:
    """Result from checking an audio segment or transcript for a wake phrase."""

    detected: bool
    transcript: str = ""
    matched_phrase: str = ""
    trailing_command: str = ""
    source: str = "none"
    ignored: bool = False


class WakeWordDetector:
    """Lightweight offline wake/sleep phrase detector.

    Note: Wake-word detection ONLY opens active voice listening.
    It is strictly separate from biometric speaker verification and NEVER authenticates identity.
    """

    DEFAULT_VOSK_CANDIDATE_DIRS = (
        Path("K:/NIRA_MODELS/vosk"),
        Path("data/models/vosk"),
    )

    def __init__(
        self,
        wake_phrases: tuple[str, ...] = DEFAULT_WAKE_PHRASES,
        sleep_phrases: tuple[str, ...] = DEFAULT_SLEEP_PHRASES,
        speech_threshold: float = 0.012,
        vosk_model_path: str | Path | None = None,
        transcriber: Callable[[np.ndarray, int], str] | None = None,
    ) -> None:
        self.wake_phrases = tuple(p.strip().lower() for p in wake_phrases if p.strip())
        self.sleep_phrases = tuple(p.strip().lower() for p in sleep_phrases if p.strip())
        self.speech_threshold = float(speech_threshold)
        self.transcriber = transcriber
        self._vosk_model = self._try_load_vosk(vosk_model_path)

    @property
    def has_vosk(self) -> bool:
        return self._vosk_model is not None

    def _try_load_vosk(self, explicit_path: str | Path | None) -> Any | None:
        candidates: list[Path] = []
        if explicit_path is not None:
            candidates.append(Path(explicit_path))
        else:
            candidates.extend(self.DEFAULT_VOSK_CANDIDATE_DIRS)

        model_dir = next((p for p in candidates if p.is_dir()), None)
        if model_dir is None:
            return None

        try:
            import vosk  # type: ignore

            vosk.SetLogLevel(-1)
            return vosk.Model(str(model_dir))
        except Exception:
            return None

    @staticmethod
    def _normalize_text(text: str) -> str:
        cleaned = re.sub(r"[^a-z0-9\s]", " ", str(text).lower())
        return " ".join(cleaned.split())

    def detect_wake_in_text(self, text: str) -> tuple[bool, str, str]:
        """Return (detected, matched_phrase, trailing_command) from recognized text."""
        norm = self._normalize_text(text)
        if not norm:
            return False, "", ""

        phrases = self.wake_phrases
        if "hey nira" in self.wake_phrases:
            phrases = phrases + DEFAULT_WAKE_VARIANTS
        for phrase in phrases:
            p_norm = self._normalize_text(phrase)
            if not p_norm:
                continue
            pattern = re.compile(rf"\b{re.escape(p_norm)}\b\s*(.*)$")
            match = pattern.search(norm)
            if match:
                trailing = match.group(1).strip()
                # Recover original casing/punctuation for trailing command where possible
                raw_pattern = re.compile(
                    r"\b" + r"[\s,.:;!?-]+".join(re.escape(tok) for tok in p_norm.split()) + r"\b[\s,.:;!?-]*(.*)$",
                    re.IGNORECASE,
                )
                raw_match = raw_pattern.search(str(text))
                if raw_match:
                    trailing = raw_match.group(1).strip()
                return True, phrase, trailing

        return False, "", ""

    def detect_sleep_in_text(self, text: str) -> bool:
        """Return True if recognized text contains an explicit stop-listening phrase."""
        norm = self._normalize_text(text)
        if not norm:
            return False
        for phrase in self.sleep_phrases:
            p_norm = self._normalize_text(phrase)
            if p_norm and re.search(rf"\b{re.escape(p_norm)}\b", norm):
                return True
        return False

    def _transcribe_with_vosk(self, audio: np.ndarray, sample_rate: int = 16000) -> str:
        if self._vosk_model is None:
            return ""
        try:
            import vosk  # type: ignore

            grammar = list(self.wake_phrases) + list(DEFAULT_WAKE_VARIANTS) + list(self.sleep_phrases) + ["[unk]"]
            rec = vosk.KaldiRecognizer(self._vosk_model, float(sample_rate), json.dumps(grammar))
            arr = np.asarray(audio, dtype=np.float32)
            pcm16 = np.clip(arr * 32767.0, -32768, 32767).astype(np.int16).tobytes()
            rec.AcceptWaveform(pcm16)
            res = json.loads(rec.FinalResult() or "{}")
            return str(res.get("text", "")).strip()
        except Exception:
            return ""

    def check_audio_for_wake(
        self,
        audio: Any,
        sample_rate: int = 16000,
    ) -> WakeDetectionResult:
        """Inspect buffered speech audio offline for wake phrase without waking LLM."""
        arr = np.asarray(audio, dtype=np.float32) if audio is not None else np.array([], dtype=np.float32)
        if arr.size == 0:
            return WakeDetectionResult(detected=False, ignored=True, source="vad")

        rms = float(np.sqrt(np.mean(np.square(arr)) + 1e-12))
        if rms < self.speech_threshold:
            return WakeDetectionResult(detected=False, ignored=True, source="vad")

        transcript = ""
        source = "none"
        if self._vosk_model is not None:
            transcript = self._transcribe_with_vosk(arr, sample_rate=sample_rate)
            source = "vosk"
        elif self.transcriber is not None:
            transcript = str(self.transcriber(arr, sample_rate) or "").strip()
            source = "transcriber"

        if not transcript:
            return WakeDetectionResult(detected=False, ignored=True, source=source)

        detected, phrase, trailing = self.detect_wake_in_text(transcript)
        return WakeDetectionResult(
            detected=detected,
            transcript=transcript,
            matched_phrase=phrase,
            trailing_command=trailing,
            source=source,
            ignored=not detected,
        )


class WakeWordSession:
    """Manages standby (idle) vs active conversation voice session lifecycle."""

    def __init__(
        self,
        detector: WakeWordDetector,
        idle_timeout_seconds: float = 30.0,
        events: Any | None = None,
        time_fn: Callable[[], float] = time.monotonic,
    ) -> None:
        self.detector = detector
        self.idle_timeout_seconds = max(1.0, float(idle_timeout_seconds))
        self.events = events
        self.time_fn = time_fn
        self._active = False
        self._last_activity_at = 0.0

    @property
    def is_active(self) -> bool:
        return self._active

    def _emit(self, name: str, data: dict[str, Any] | None = None) -> None:
        if self.events is not None:
            self.events.publish(NiraEvent(name=name, data=data or {}))

    def activate(self, phrase: str = "hey nira", source: str = "wake_word") -> None:
        self._active = True
        self._last_activity_at = self.time_fn()
        self._emit(WAKE_WORD_DETECTED, {"phrase": phrase, "source": source})
        self._emit(LISTENING_STARTED, {"mode": "hands_free", "phrase": phrase})

    def touch(self) -> None:
        if self._active:
            self._last_activity_at = self.time_fn()

    def deactivate(self, reason: str = "manual") -> None:
        if not self._active:
            return
        self._active = False
        self._emit(LISTENING_STOPPED, {"reason": reason})

    def is_timed_out(self) -> bool:
        if not self._active:
            return False
        return (self.time_fn() - self._last_activity_at) >= self.idle_timeout_seconds

    def process_standby_audio(
        self,
        audio: Any,
        sample_rate: int = 16000,
    ) -> WakeDetectionResult:
        """Process audio captured while idle: activate on wake word, ignore everything else."""
        res = self.detector.check_audio_for_wake(audio, sample_rate=sample_rate)
        if res.detected:
            self.activate(phrase=res.matched_phrase, source=res.source)
        return res

    def check_active_transition(self, transcript: str = "") -> tuple[bool, str]:
        """Determine whether an active session should return to standby ('stop listening' or timeout)."""
        if not self._active:
            return True, "already_idle"
        if transcript and self.detector.detect_sleep_in_text(transcript):
            self.deactivate(reason="sleep_phrase")
            return True, "sleep_phrase"
        if self.is_timed_out():
            self.deactivate(reason="timeout")
            return True, "timeout"
        return False, ""
