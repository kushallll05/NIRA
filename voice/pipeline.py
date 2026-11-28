import re
import time
import queue
import threading
import numpy as np
import sounddevice as sd
from PyQt6.QtCore import QObject, pyqtSignal


def calculate_normalized_rms(samples, gain: float = 3.5) -> float:
    """Compute a normalized RMS amplitude in [0.0, 1.0] from PCM audio samples."""
    if samples is None:
        return 0.0
    try:
        arr = np.asarray(samples)
    except Exception:
        return 0.0
    if arr.size == 0:
        return 0.0
    if np.issubdtype(arr.dtype, np.integer):
        norm = arr.astype(np.float32) / 32768.0
    else:
        norm = arr.astype(np.float32)
    rms = float(np.sqrt(np.mean(np.square(norm))))
    return max(0.0, min(1.0, rms * gain))


EMOJI_PATTERN = re.compile(
    "["
    "\U0001F1E6-\U0001F1FF"
    "\U0001F300-\U0001FAFF"
    "\U00002600-\U000027BF"
    "\U0001F3FB-\U0001F3FF"
    "\u200d\uFE0F\uFE0E"
    "]+"
)


def clean_text_for_speech(text: str) -> str:
    """Remove emojis and clean whitespace from text before TTS synthesis."""
    text = EMOJI_PATTERN.sub("", text)
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"\s+([,.!?])", r"\1", text)
    return text.strip()


class AdaptiveTextBuffer:
    """Thread-safe text buffer that adaptively emits speakable text chunks

    at natural sentence or clause boundaries while text is being streamed.
    """

    def __init__(
        self,
        min_first_chunk_chars: int = 18,
        min_first_chunk_words: int = 3,
        min_clause_chars: int = 35,
        max_chunk_chars: int = 160,
    ):
        self.min_first_chunk_chars = min_first_chunk_chars
        self.min_first_chunk_words = min_first_chunk_words
        self.min_clause_chars = min_clause_chars
        self.max_chunk_chars = max_chunk_chars
        self.buffer = ""
        self.is_first_chunk = True
        self.lock = threading.Lock()

    def add_token(self, token: str) -> list[str]:
        with self.lock:
            self.buffer += token
            return self._extract_chunks()

    def _extract_chunks(self) -> list[str]:
        chunks = []
        while True:
            chunk = self._extract_one_chunk()
            if not chunk:
                break
            clean_chunk = clean_text_for_speech(chunk)
            if clean_chunk and any(c.isalnum() for c in clean_chunk):
                chunks.append(clean_chunk)
                self.is_first_chunk = False
        return chunks

    def _extract_one_chunk(self) -> str | None:
        stripped = self.buffer.lstrip()
        if not stripped:
            self.buffer = ""
            return None

        # 1. Natural sentence boundary: [.!?] followed by whitespace
        for match in re.finditer(r'([.!?][\'"]?)\s+', self.buffer):
            candidate = self.buffer[:match.end()].strip()
            words = candidate.split()
            if len(candidate) >= self.min_first_chunk_chars or len(words) >= self.min_first_chunk_words:
                self.buffer = self.buffer[match.end():]
                return candidate
            elif not self.is_first_chunk and len(candidate) >= 10:
                self.buffer = self.buffer[match.end():]
                return candidate

        # 2. Natural clause boundary if buffer has accumulated enough text
        if len(self.buffer) >= self.min_clause_chars:
            for clause_match in re.finditer(r'([,;:])\s+', self.buffer):
                if clause_match.end() >= self.min_clause_chars:
                    candidate = self.buffer[:clause_match.end()].strip()
                    self.buffer = self.buffer[clause_match.end():]
                    return candidate

        # 3. Buffer length limit exceeded without punctuation: split on last word boundary
        if len(self.buffer) >= self.max_chunk_chars:
            space_idx = self.buffer.rfind(" ", 0, self.max_chunk_chars)
            if space_idx > self.min_clause_chars:
                candidate = self.buffer[:space_idx].strip()
                self.buffer = self.buffer[space_idx + 1:]
                return candidate

        return None

    def flush(self) -> list[str]:
        with self.lock:
            remaining = clean_text_for_speech(self.buffer)
            self.buffer = ""
            if remaining and any(c.isalnum() for c in remaining):
                return [remaining]
            return []


class TTSProducerThread(threading.Thread):
    """Worker thread that consumes text chunks and synthesizes audio concurrently."""

    def __init__(
        self,
        text_queue: queue.Queue,
        audio_queue: queue.Queue,
        voice_controller,
        stop_event: threading.Event,
    ):
        super().__init__(name="NIRA-TTS-Producer", daemon=True)
        self.text_queue = text_queue
        self.audio_queue = audio_queue
        self.voice_controller = voice_controller
        self.stop_event = stop_event

    def run(self):
        while not self.stop_event.is_set():
            try:
                item = self.text_queue.get(timeout=0.1)
            except queue.Empty:
                continue

            if item is None:
                # End of text generation stream
                self.audio_queue.put(None)
                break

            if self.stop_event.is_set():
                break

            text_chunk = item.strip()
            if not text_chunk:
                continue

            try:
                samples = self.voice_controller.synthesize_chunk(text_chunk)
                if samples is not None and len(samples) > 0:
                    self.audio_queue.put((samples, 24000))
                else:
                    raise RuntimeError("No audio samples produced by synthesizer.")
            except Exception as exc:
                print(
                    f"[TTS ERROR] Edge TTS failed: {type(exc).__name__}: {exc}",
                    flush=True,
                )
                print(
                    "[TTS] No Emma audio played. Using offline fallback.",
                    flush=True,
                )
                self.audio_queue.put(("fallback", text_chunk))


class AudioConsumerThread(threading.Thread):
    """Worker thread that consumes synthesized audio chunks and plays them

    strictly in order with zero overlap.
    """

    def __init__(
        self,
        audio_queue: queue.Queue,
        voice_controller,
        stop_event: threading.Event,
        on_audio_start=None,
        on_audio_finish=None,
        on_timing=None,
        on_amplitude=None,
        audio_player=None,
    ):
        super().__init__(name="NIRA-Audio-Consumer", daemon=True)
        self.audio_queue = audio_queue
        self.voice_controller = voice_controller
        self.stop_event = stop_event
        self.on_audio_start = on_audio_start
        self.on_audio_finish = on_audio_finish
        self.on_timing = on_timing
        self.on_amplitude = on_amplitude
        self.audio_player = audio_player or getattr(voice_controller, "audio_player", None)

        self.first_token_time: float | None = None
        self.first_audio_time: float | None = None
        self._speech_started_emitted = False

    def run(self):
        stream = None
        try:
            while not self.stop_event.is_set():
                try:
                    item = self.audio_queue.get(timeout=0.1)
                except queue.Empty:
                    continue

                if item is None:
                    # End of audio stream
                    break

                if self.stop_event.is_set():
                    break

                # Measure time to first audible audio
                if not self._speech_started_emitted:
                    self.first_audio_time = time.perf_counter()
                    if self.first_token_time is not None:
                        ttfa = self.first_audio_time - self.first_token_time
                        print(
                            f"[TIMING] Time from first model token to first audible audio: {ttfa:.2f}s",
                            flush=True,
                        )
                        if self.on_timing:
                            self.on_timing(ttfa)
                    self._speech_started_emitted = True
                    if self.on_audio_start:
                        self.on_audio_start()

                # Fallback playback branch
                if (
                    isinstance(item, tuple)
                    and len(item) == 2
                    and isinstance(item[0], str)
                    and item[0] == "fallback"
                ):
                    if stream is not None:
                        try:
                            stream.stop()
                            stream.close()
                        except Exception:
                            pass
                        stream = None

                    text = item[1]
                    speaker = getattr(self.voice_controller, "speaker", None)
                    if speaker is not None:
                        try:
                            speaker.say(text)
                            speaker.runAndWait()
                        except Exception as fb_exc:
                            print(
                                f"[TTS ERROR] Offline fallback failed: {fb_exc}",
                                flush=True,
                            )
                    else:
                        print(
                            "[TTS ERROR] Offline fallback speaker not available.",
                            flush=True,
                        )
                    continue

                # Normal PCM playback branch
                samples, samplerate = item
                if len(samples) == 0:
                    continue

                if self.audio_player is not None:
                    try:
                        if self.on_amplitude:
                            self.on_amplitude(calculate_normalized_rms(samples))
                        self.audio_player.play(samples, samplerate)
                    except Exception as exc:
                        print(
                            f"[TTS PLAYBACK ERROR] {type(exc).__name__}: {exc}",
                            flush=True,
                        )
                    continue

                if stream is None:
                    try:
                        stream = sd.OutputStream(
                            samplerate=samplerate,
                            channels=1,
                            dtype="int16",
                            blocksize=2048,
                        )
                        stream.start()
                    except Exception as exc:
                        print(
                            f"[TTS PLAYBACK ERROR] {type(exc).__name__}: {exc}",
                            flush=True,
                        )
                        stream = None

                if stream is not None:
                    try:
                        # Write small sub-chunks so orb voice reactivity updates smoothly.
                        slice_size = 1024
                        for offset in range(0, len(samples), slice_size):
                            if self.stop_event.is_set():
                                break
                            chunk = samples[offset : offset + slice_size]
                            if self.on_amplitude:
                                self.on_amplitude(calculate_normalized_rms(chunk))
                            stream.write(chunk)
                    except Exception as exc:
                        print(
                            f"[TTS PLAYBACK ERROR] {type(exc).__name__}: {exc}",
                            flush=True,
                        )
                else:
                    if self.on_amplitude:
                        self.on_amplitude(calculate_normalized_rms(samples))
                    time.sleep(min(0.05, len(samples) / samplerate))

        finally:
            if stream is not None:
                try:
                    stream.stop()
                    stream.close()
                except Exception:
                    pass
            if self.on_amplitude:
                try:
                    self.on_amplitude(0.0)
                except Exception:
                    pass
            if self.on_audio_finish:
                self.on_audio_finish()


class ConcurrentSpeechPipeline(QObject):
    """Pipeline coordinating concurrent text streaming, TTS synthesis, and audio playback."""

    speech_started = pyqtSignal()
    speech_finished = pyqtSignal()
    pipeline_idle = pyqtSignal()
    timing_measured = pyqtSignal(float)
    amplitude_changed = pyqtSignal(float)

    def __init__(
        self,
        voice_controller,
        bridge=None,
        on_speech_started=None,
        on_speech_finished=None,
        on_idle=None,
        on_timing=None,
        on_amplitude=None,
        audio_player=None,
    ):
        super().__init__()
        self.voice_controller = voice_controller
        self.bridge = bridge
        self.on_speech_started = on_speech_started
        self.on_speech_finished = on_speech_finished
        self.on_idle = on_idle
        self.on_timing = on_timing
        self.on_amplitude = on_amplitude
        self.audio_player = audio_player or getattr(voice_controller, "audio_player", None)

        self.buffer = AdaptiveTextBuffer()
        self.text_queue = queue.Queue()
        self.audio_queue = queue.Queue()
        self.stop_event = threading.Event()

        self.is_generating = False
        self.is_playing = False
        self.first_token_time: float | None = None

        self.producer = None
        self.consumer = None

    def start(self):
        """Start the background TTS producer and audio consumer threads."""
        self.is_generating = True
        self.is_playing = False
        self.first_token_time = None
        self.stop_event.clear()

        self.producer = TTSProducerThread(
            text_queue=self.text_queue,
            audio_queue=self.audio_queue,
            voice_controller=self.voice_controller,
            stop_event=self.stop_event,
        )

        self.consumer = AudioConsumerThread(
            audio_queue=self.audio_queue,
            voice_controller=self.voice_controller,
            stop_event=self.stop_event,
            on_audio_start=self._handle_audio_start,
            on_audio_finish=self._handle_audio_finish,
            on_timing=self._handle_timing,
            on_amplitude=self._handle_amplitude,
            audio_player=self.audio_player,
        )

        self.producer.start()
        self.consumer.start()

    def add_token(self, token: str):
        """Accept an incoming token from Dolphin text generation."""
        if not token:
            return

        if self.first_token_time is None and token.strip():
            self.first_token_time = time.perf_counter()
            if self.consumer:
                self.consumer.first_token_time = self.first_token_time

        chunks = self.buffer.add_token(token)
        for chunk in chunks:
            self.text_queue.put(chunk)

    def finish_text(self):
        """Called when Dolphin finishes streaming text: flush remaining text and close queue."""
        self.is_generating = False
        remaining_chunks = self.buffer.flush()
        for chunk in remaining_chunks:
            self.text_queue.put(chunk)

        # Sentinel to signal TTS producer that text input is complete
        self.text_queue.put(None)

        # If no audio was ever produced or enqueued, check if pipeline is idle
        if not self.is_playing and self.text_queue.empty() and self.audio_queue.empty():
            self._check_idle()

    def _handle_audio_start(self):
        self.is_playing = True
        if self.bridge is not None:
            self.bridge.current_state = "speaking"
        if self.on_speech_started:
            self.on_speech_started()
        self.speech_started.emit()

    def _handle_audio_finish(self):
        self.is_playing = False
        self._handle_amplitude(0.0)
        if self.on_speech_finished:
            self.on_speech_finished()
        self.speech_finished.emit()
        self._check_idle()

    def _handle_amplitude(self, amplitude: float):
        clamped = max(0.0, min(1.0, float(amplitude)))
        if self.on_amplitude:
            try:
                self.on_amplitude(clamped)
            except Exception:
                pass
        try:
            self.amplitude_changed.emit(clamped)
        except RuntimeError:
            pass

    def _handle_timing(self, ttfa: float):
        if self.on_timing:
            self.on_timing(ttfa)
        self.timing_measured.emit(ttfa)

    def _check_idle(self):
        if not self.is_generating and not self.is_playing:
            if self.bridge is not None:
                self.bridge.current_state = "idle"
            if self.on_idle:
                self.on_idle()
            self.pipeline_idle.emit()

    def stop(self):
        """Immediately cancel and terminate all pipeline workers."""
        self.stop_event.set()
        # Drain queues
        while not self.text_queue.empty():
            try:
                self.text_queue.get_nowait()
            except queue.Empty:
                break
        while not self.audio_queue.empty():
            try:
                self.audio_queue.get_nowait()
            except queue.Empty:
                break

        # Send sentinels to wake up waiting threads
        self.text_queue.put(None)
        self.audio_queue.put(None)

        if self.producer and self.producer.is_alive():
            self.producer.join(timeout=1.0)
        if self.consumer and self.consumer.is_alive():
            self.consumer.join(timeout=1.0)

        self.is_generating = False
        self.is_playing = False
        self._handle_amplitude(0.0)
        if self.bridge is not None:
            self.bridge.current_state = "idle"

    def is_running(self) -> bool:
        return (
            self.is_generating
            or self.is_playing
            or (self.producer is not None and self.producer.is_alive())
            or (self.consumer is not None and self.consumer.is_alive())
        )

    def isRunning(self) -> bool:
        """Qt compatibility alias for is_running()."""
        return self.is_running()
