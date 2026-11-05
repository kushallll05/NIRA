
import asyncio
import re
import tempfile
import threading
import time
import wave
from pathlib import Path

import edge_tts
import numpy as np
import pyttsx3
import pygame
import sounddevice as sd
from faster_whisper import WhisperModel


class VoiceController:
    """Push-to-talk voice controller for NIRA."""

    SAMPLE_RATE = 16000
    MAX_LISTEN_SECONDS = 15
    SILENCE_SECONDS = 1.5
    SPEECH_THRESHOLD = 0.012
    BLOCK_DURATION = 0.25

    PREFERRED_MICROPHONE = "noise buds n1 pro"
    MODEL_NAME = "small.en"
    MODEL_CACHE = "K:/NIRA_MODELS"
    EDGE_VOICE = "en-US-EmmaMultilingualNeural"

    
    def __init__(self, chat_handler, model_path=None, load_whisper=True):
        self.chat_handler = chat_handler
        self.stop_event = threading.Event()
        self.state = "idle"
        self.edge_voice = self.EDGE_VOICE
        self.model = None
        self.edge_audio_started = threading.Event()

        if load_whisper:
            print("Voice: loading Whisper model...", flush=True)
            self.model = WhisperModel(
                str(model_path or self.MODEL_NAME),
                device="cpu",
                compute_type="int8",
                download_root=self.MODEL_CACHE,
            )

        # Offline fallback.
        try:
            self.speaker = pyttsx3.init()
            self.speaker.setProperty("rate", 185)
            self._configure_offline_voice()
        except Exception as exc:
            self.speaker = None
            print(f"Offline voice initialization failed: {exc}", flush=True)

        try:
            pygame.mixer.init()
            self.pygame_ready = True
        except Exception as exc:
            self.pygame_ready = False
            print(f"Audio playback initialization failed: {exc}")

    def _configure_offline_voice(self):
        """Prefer a likely female Windows voice for offline speech."""
        try:
            voices = self.speaker.getProperty("voices") or []
            markers = (
                "zira", "hazel", "susan", "helen", "female",
                "aria", "jenny", "samantha", "eva",
            )

            for voice in voices:
                label = (
                    f"{getattr(voice, 'name', '')} "
                    f"{getattr(voice, 'id', '')}"
                ).lower()

                if any(marker in label for marker in markers):
                    self.speaker.setProperty("voice", voice.id)
                    print(
                        f"Offline fallback voice: {voice.name}",
                        flush=True,
                    )
                    return

            print(
                "No recognizable female offline voice found. "
                "Windows may use its default voice.",
                flush=True,
            )
        except Exception as exc:
            print(
                f"Could not configure offline voice: {exc}",
                flush=True,
            )

    def _set_state(self, state):
        self.state = state
        print(f"\n[NIRA: {state.upper()}]", flush=True)

    def _get_microphone_candidates(self):
        """Return preferred, default and fallback microphone devices."""
        devices = sd.query_devices()
        hostapis = sd.query_hostapis()
        candidates = []

        for index, device in enumerate(devices):
            if device["max_input_channels"] <= 0:
                continue

            host_name = hostapis[device["hostapi"]]["name"]
            device_name = device["name"].lower()

            if (
                self.PREFERRED_MICROPHONE in device_name
                and host_name == "Windows WASAPI"
            ):
                candidates.append(index)

        default_device = sd.default.device
        default_input = default_device[0] if default_device else None

        if default_input is not None and int(default_input) >= 0:
            default_input = int(default_input)

            if (
                default_input < len(devices)
                and devices[default_input]["max_input_channels"] > 0
                and default_input not in candidates
            ):
                candidates.append(default_input)

        for index, device in enumerate(devices):
            if (
                device["max_input_channels"] > 0
                and index not in candidates
            ):
                candidates.append(index)

        return candidates

    def _record_audio(self):
        """Record one utterance using the first microphone that opens."""
        audio_chunks = []
        speech_started = False
        silence_duration = 0.0
        candidates = self._get_microphone_candidates()

        if not candidates:
            raise RuntimeError("No microphone is available.")

        last_error = None

        for device_index in candidates:
            try:
                device_info = sd.query_devices(device_index)
                hostapi = sd.query_hostapis(
                    device_info["hostapi"]
                )["name"]

                rates = [self.SAMPLE_RATE]
                native_rate = int(
                    device_info["default_samplerate"]
                )

                if native_rate not in rates:
                    rates.append(native_rate)

                for sample_rate in rates:
                    audio_chunks.clear()
                    speech_started = False
                    silence_duration = 0.0
                    start_time = time.monotonic()

                    print(
                        f"Microphone: {device_info['name']} "
                        f"({hostapi}, {sample_rate} Hz)",
                        flush=True,
                    )

                    try:
                        with sd.InputStream(
                            device=device_index,
                            samplerate=sample_rate,
                            channels=1,
                            dtype="float32",
                            blocksize=int(
                                sample_rate * self.BLOCK_DURATION
                            ),
                        ) as stream:
                            print("Speak now...", flush=True)

                            while (
                                not self.stop_event.is_set()
                                and time.monotonic() - start_time
                                < self.MAX_LISTEN_SECONDS
                            ):
                                frames = int(
                                    sample_rate * self.BLOCK_DURATION
                                )
                                data, _overflowed = stream.read(frames)
                                chunk = data[:, 0].copy()
                                audio_chunks.append(chunk)

                                rms = float(
                                    np.sqrt(
                                        np.mean(chunk ** 2) + 1e-12
                                    )
                                )

                                if rms > self.SPEECH_THRESHOLD:
                                    speech_started = True
                                    silence_duration = 0.0
                                elif speech_started:
                                    silence_duration += (
                                        self.BLOCK_DURATION
                                    )

                                if (
                                    speech_started
                                    and silence_duration
                                    >= self.SILENCE_SECONDS
                                ):
                                    break

                        if not speech_started:
                            return None

                        audio = np.concatenate(audio_chunks)

                        if sample_rate != self.SAMPLE_RATE:
                            from math import gcd
                            from scipy.signal import resample_poly

                            common = gcd(
                                sample_rate,
                                self.SAMPLE_RATE,
                            )
                            audio = resample_poly(
                                audio,
                                self.SAMPLE_RATE // common,
                                sample_rate // common,
                            )

                        return np.asarray(audio, dtype=np.float32)

                    except (sd.PortAudioError, ValueError) as exc:
                        last_error = exc
                        print(
                            f"Could not use {device_info['name']} "
                            f"at {sample_rate} Hz: {exc}",
                            flush=True,
                        )

            except Exception as exc:
                last_error = exc
                print(
                    f"Could not open microphone {device_index}: {exc}",
                    flush=True,
                )

        raise RuntimeError(
            f"Could not open any microphone. Last error: {last_error}"
        )

    def listen_once(self):
        """Record speech and transcribe it with Faster-Whisper."""
        self._set_state("listening")

        try:
            audio = self._record_audio()

            if audio is None or audio.size == 0:
                print("No clear speech detected.")
                return ""

            peak = float(np.max(np.abs(audio)))

            if peak < 0.001:
                print("Recording was too quiet.")
                return ""

            if peak > 1.0:
                audio = audio / peak

            with tempfile.NamedTemporaryFile(
                suffix=".wav", delete=False
            ) as temp:
                audio_path = Path(temp.name)

            try:
                audio_int16 = np.clip(
                    audio * 32767, -32768, 32767
                ).astype(np.int16)

                with wave.open(str(audio_path), "wb") as wav:
                    wav.setnchannels(1)
                    wav.setsampwidth(2)
                    wav.setframerate(self.SAMPLE_RATE)
                    wav.writeframes(audio_int16.tobytes())

                self._set_state("transcribing")
                print("Transcribing with Whisper...", flush=True)

                segments, _info = self.model.transcribe(
                    str(audio_path),
                    language="en",
                    beam_size=5,
                    vad_filter=True,
                    condition_on_previous_text=False,
                )

                return " ".join(
                    segment.text.strip() for segment in segments
                ).strip()

            finally:
                audio_path.unlink(missing_ok=True)

        finally:
            self._set_state("idle")

    @staticmethod
    def _split_speech_chunks(text, max_chars=220):
        """Split a reply into short chunks for earlier playback."""
        text = " ".join(str(text).split())

        if not text:
            return []

        sentences = re.split(r"(?<=[.!?])\s+", text)
        chunks = []
        current = ""

        for sentence in sentences:
            sentence = sentence.strip()

            if not sentence:
                continue

            while len(sentence) > max_chars:
                split_at = sentence.rfind(" ", 0, max_chars)

                if split_at <= 0:
                    split_at = max_chars

                piece = sentence[:split_at].strip()
                sentence = sentence[split_at:].strip()

                if current:
                    chunks.append(current)
                    current = ""

                if piece:
                    chunks.append(piece)

            if not current:
                current = sentence
            elif len(current) + 1 + len(sentence) <= max_chars:
                current += " " + sentence
            else:
                chunks.append(current)
                current = sentence

        if current:
            chunks.append(current)

        return chunks
    

    def synthesize_chunk(self, text: str):
        """Synthesize a text chunk with Emma Edge TTS, returning int16 PCM at 24000Hz."""
        if not text or not str(text).strip():
            return None

        text = str(text).strip()
        import subprocess
        import imageio_ffmpeg

        ffmpeg_path = imageio_ffmpeg.get_ffmpeg_exe()

        async def _fetch():
            communicate = edge_tts.Communicate(
                text,
                self.edge_voice,
                rate="-5%",
                pitch="-2Hz",
            )
            chunks = []
            async for item in communicate.stream():
                if self.stop_event.is_set():
                    break
                if item.get("type") == "audio":
                    data = item.get("data", b"")
                    if data:
                        chunks.append(data)
            return b"".join(chunks)

        mp3_data = asyncio.run(asyncio.wait_for(_fetch(), timeout=30))
        if not mp3_data:
            raise RuntimeError("Emma returned no audio packets.")

        process = subprocess.Popen(
            [
                ffmpeg_path,
                "-hide_banner",
                "-loglevel", "error",
                "-f", "mp3",
                "-i", "pipe:0",
                "-vn",
                "-f", "s16le",
                "-acodec", "pcm_s16le",
                "-ac", "1",
                "-ar", "24000",
                "pipe:1",
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
        pcm_data, _ = process.communicate(input=mp3_data, timeout=10)
        usable = len(pcm_data) - (len(pcm_data) % 2)
        if usable == 0:
            raise RuntimeError("FFmpeg decoded 0 PCM bytes.")

        return np.frombuffer(pcm_data[:usable], dtype=np.int16)

    def _speak_edge(self, text):
        """Stream Emma's MP3 output through FFmpeg into sounddevice."""
        self.edge_audio_started.clear()
        import subprocess
        import imageio_ffmpeg

        ffmpeg_path = imageio_ffmpeg.get_ffmpeg_exe()
        started = time.perf_counter()
        first_pcm_time = None
        playback_errors = []
        playback_started = threading.Event()
        playback_finished = threading.Event()

        process = subprocess.Popen(
            [
                ffmpeg_path,
                "-hide_banner",
                "-loglevel", "error",
                "-f", "mp3",
                "-probesize", "32",
                "-analyzeduration", "0",
                "-i", "pipe:0",
                "-vn",
                "-flush_packets", "1",
                "-f", "s16le",
                "-acodec", "pcm_s16le",
                "-ac", "1",
                "-ar", "24000",
                "pipe:1",
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            bufsize=0,
        )

        def playback_worker():
            nonlocal first_pcm_time

            try:
                with sd.OutputStream(
                    samplerate=24000,
                    channels=1,
                    dtype="int16",
                    blocksize=2048,
                ) as output:
                    playback_started.set()

                    while True:
                        # Read a small amount so playback can start early.
                        data = process.stdout.read(2048)

                        if not data:
                            break

                        usable = len(data) - (len(data) % 2)
                        if not usable:
                            continue

                        if first_pcm_time is None:
                            first_pcm_time = time.perf_counter() - started
                            print(
                                f"[TIMING] Emma first decoded PCM: "
                                f"{first_pcm_time:.2f}s",
                                flush=True,
                            )

                        samples = np.frombuffer(
                            data[:usable], dtype=np.int16
                        )
                        self.edge_audio_started.set()
                        output.write(samples)

            except Exception as exc:
                playback_errors.append(exc)
                print(
                    f"[TTS PLAYBACK ERROR] {type(exc).__name__}: {exc}",
                    flush=True,
                )
            finally:
                playback_finished.set()

        playback_thread = threading.Thread(
            target=playback_worker,
            name="NIRA-Emma-Playback",
            daemon=True,
        )
        playback_thread.start()

        async def stream_emma():
            packet_count = 0

            communicate = edge_tts.Communicate(
                text,
                self.edge_voice,
                rate="-5%",
                pitch="-2Hz",
            )

            async for item in communicate.stream():
                if self.stop_event.is_set():
                    break

                if item.get("type") != "audio":
                    continue

                data = item.get("data", b"")
                if not data:
                    continue

                process.stdin.write(data)
                process.stdin.flush()
                packet_count += 1

            return packet_count

        packet_count = 0

        try:
            if not playback_started.wait(timeout=5):
                raise RuntimeError(
                    "Could not initialize the audio playback stream."
                )

            packet_count = asyncio.run(
                asyncio.wait_for(stream_emma(), timeout=60)
            )

        finally:
            try:
                process.stdin.close()
            except (BrokenPipeError, OSError, AttributeError):
                pass

            # Closing stdin signals end-of-stream to FFmpeg.
            # Keep draining stdout while FFmpeg flushes its final PCM.
            playback_thread.join(timeout=30)

            if playback_thread.is_alive():
                process.kill()
                playback_thread.join(timeout=5)
                raise RuntimeError(
                    "Audio playback thread did not finish."
                )

            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()

            try:
                process.stdout.close()
            except (OSError, AttributeError):
                pass

        if playback_errors:
            raise RuntimeError(
                f"Audio playback failed: {playback_errors[0]}"
            )

        if process.returncode != 0:
            raise RuntimeError(
                f"FFmpeg exited with code {process.returncode}."
            )

        if packet_count == 0:
            raise RuntimeError("Emma returned no audio packets.")

        print(
            f"[TIMING] Emma streaming finished in "
            f"{time.perf_counter() - started:.2f}s; "
            f"received {packet_count} packets.",
            flush=True,
        )

    def speak(self, text):
        """Use Emma online, with a logged offline fallback."""
        if not text or not str(text).strip():
            return

        text = str(text).strip()
        self._set_state("speaking")

        try:
            print("[TTS DEBUG] Starting Emma speech...", flush=True)
            self._speak_edge(text)
            print("[TTS DEBUG] Emma speech method returned.", flush=True)

        except Exception as exc:
            print(
                f"[TTS ERROR] Edge TTS failed: "
                f"{type(exc).__name__}: {exc}",
                flush=True,
            )

            if self.edge_audio_started.is_set():
                print(
                    "[TTS] Partial Emma playback detected. "
                    "Skipping offline fallback to prevent replay.",
                    flush=True,
                )
            else:
                print(
                    "[TTS] No Emma audio played. "
                    "Using offline fallback.",
                    flush=True,
                )
                if self.speaker is not None:
                    try:
                        self.speaker.say(text)
                        self.speaker.runAndWait()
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

        finally:
            self._set_state("idle")

    @staticmethod
    def _normalise_for_comparison(text):
        """Normalize text for detecting an exact input echo."""
        return " ".join(
            str(text).casefold().split()
        ).strip(" .!?,'\"")

    def run(self):
        """Run the push-to-talk voice interface."""
        print("\nNIRA Voice Control")
        print("Press ENTER to speak.")
        print("Type 'q' and press ENTER to exit.")
        print("Microphone is active only during listening sessions.")

        try:
            while not self.stop_event.is_set():
                command = input(
                    "\n[ENTER = speak | q = quit] "
                )

                if command.strip().lower() == "q":
                    break

                try:
                    transcript = self.listen_once()

                    if not transcript:
                        continue

                    print(f"You: {transcript}", flush=True)

                    self._set_state("thinking")
                    response = self.chat_handler(transcript)

                    if response is None:
                        print(
                            "NIRA returned no response. "
                            "Check NiraCore.chat().",
                            flush=True,
                        )
                        continue

                    response_text = str(response).strip()
                    # Keep spoken replies concise for natural conversation.
                    spoken_text = response_text

                    if len(spoken_text) > 600:
                        spoken_text = spoken_text[:600].rsplit(" ", 1)[0].rstrip()
                        spoken_text += "... I can explain more if you'd like."
                    print(f"NIRA: {response_text}", flush=True)

                    if (
                        self._normalise_for_comparison(response_text)
                        == self._normalise_for_comparison(transcript)
                    ):
                        print(
                            "DIAGNOSTIC: chat_handler returned the "
                            "input unchanged. Inspect NiraCore.chat() "
                            "and ModelManager response handling.",
                            flush=True,
                        )
                        continue

                    self.speak(spoken_text)

                except Exception as exc:
                    print(f"Voice error: {exc}", flush=True)

        except (KeyboardInterrupt, EOFError):
            print("\nVoice control interrupted.")

        finally:
            self.stop_event.set()

            try:
                self.speaker.stop()
            except Exception:
                pass

            try:
                if self.pygame_ready:
                    pygame.mixer.music.stop()
                    pygame.mixer.quit()
            except Exception:
                pass

            self._set_state("idle")
            print("Voice control stopped.", flush=True)
