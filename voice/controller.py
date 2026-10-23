
import os
import tempfile
import threading
import time
from pathlib import Path

import numpy as np
import pyttsx3
import sounddevice as sd
from faster_whisper import WhisperModel


class VoiceController:
    """Offline voice recognition and speech output for NIRA."""

    SAMPLE_RATE = 16000
    MAX_LISTEN_SECONDS = 15
    SILENCE_SECONDS = 1.5
    INPUT_DEVICE = 33  # Noise Buds microphone; change if needed

    def __init__(self, chat_handler, model_path=None):
        self.chat_handler = chat_handler
        self.stop_event = threading.Event()
        self.state = "idle"

        print("Voice: loading Whisper small.en model...")
        self.model = WhisperModel(
            model_path or "small.en",
            device="cpu",
            compute_type="int8",
        )

        self.speaker = pyttsx3.init()
        self.speaker.setProperty("rate", 180)

    def _set_state(self, state):
        self.state = state
        print(f"\n[NIRA: {state.upper()}]")

    def listen_once(self):
        """Record speech, stop after silence, then transcribe."""
        audio_chunks = []
        speech_started = False
        silence_duration = 0.0
        start_time = time.monotonic()
        block_duration = 0.25
        block_size = int(self.SAMPLE_RATE * block_duration)

        self._set_state("listening")
        print("Speak now...")

        try:
            with sd.InputStream(
                device=self.INPUT_DEVICE,
                samplerate=self.SAMPLE_RATE,
                channels=1,
                dtype="float32",
                blocksize=block_size,
            ) as stream:
                while (
                    not self.stop_event.is_set()
                    and time.monotonic() - start_time < self.MAX_LISTEN_SECONDS
                ):
                    data, overflowed = stream.read(block_size)
                    chunk = data[:, 0].copy()
                    audio_chunks.append(chunk)

                    # Simple energy-based silence detection.
                    rms = float(np.sqrt(np.mean(chunk ** 2) + 1e-12))

                    if rms > 0.012:
                        speech_started = True
                        silence_duration = 0.0
                    elif speech_started:
                        silence_duration += block_duration

                    if speech_started and silence_duration >= self.SILENCE_SECONDS:
                        break

        except sd.PortAudioError as exc:
            raise RuntimeError(
                f"Microphone unavailable (device {self.INPUT_DEVICE}): {exc}"
            ) from exc

        finally:
            self._set_state("idle")

        if not speech_started or not audio_chunks:
            return ""

        audio = np.concatenate(audio_chunks)

        # Save temporary audio so Whisper can transcribe it reliably.
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as temp:
            audio_path = Path(temp.name)

        try:
            import wave

            audio_int16 = np.clip(audio * 32767, -32768, 32767).astype(np.int16)

            with wave.open(str(audio_path), "wb") as wav:
                wav.setnchannels(1)
                wav.setsampwidth(2)
                wav.setframerate(self.SAMPLE_RATE)
                wav.writeframes(audio_int16.tobytes())

            self._set_state("thinking")
            print("Transcribing with Whisper...")

            segments, info = self.model.transcribe(
                str(audio_path),
                language="en",
                beam_size=5,
                vad_filter=True,
                condition_on_previous_text=False,
            )

            transcript = " ".join(
                segment.text.strip() for segment in segments
            ).strip()

            return transcript

        finally:
            audio_path.unlink(missing_ok=True)

    def speak(self, text):
        if not text or not text.strip():
            return

        self._set_state("speaking")
        try:
            self.speaker.say(text)
            self.speaker.runAndWait()
        finally:
            self._set_state("idle")

    def run(self):
        print("\nNIRA Voice Control")
        print("Press ENTER to speak.")
        print("Type 'q' and press ENTER to exit.")
        print("Microphone activates only during each listening session.")

        try:
            while not self.stop_event.is_set():
                command = input("\n[ENTER = speak | q = quit] ")

                if command.strip().lower() == "q":
                    break

                try:
                    transcript = self.listen_once()

                    if not transcript:
                        print("No clear speech detected. Try again.")
                        continue

                    print(f"You: {transcript}")

                    self._set_state("thinking")
                    response = self.chat_handler(transcript)
                    print(f"NIRA: {response}")
                    self.speak(str(response))

                except Exception as exc:
                    print(f"Voice error: {exc}")

        except (KeyboardInterrupt, EOFError):
            print("\nVoice control interrupted.")

        finally:
            self.stop_event.set()
            self.speaker.stop()
            self._set_state("idle")
            print("Voice control stopped.")
