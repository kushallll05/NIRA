
import asyncio
import subprocess
import imageio_ffmpeg
import sounddevice as sd
import numpy as np
import edge_tts
import time


async def main():
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    audio = bytearray()

    print("Generating Emma test audio...")
    communicate = edge_tts.Communicate(
        "Hello Kushal. This is Emma testing audio playback.",
        "en-US-EmmaMultilingualNeural",
    )

    async for item in communicate.stream():
        if item.get("type") == "audio":
            audio.extend(item.get("data", b""))

    print("MP3 bytes received:", len(audio))

    if not audio:
        raise RuntimeError("Edge TTS returned no audio.")

    result = subprocess.run(
        [
            ffmpeg, "-hide_banner", "-loglevel", "error",
            "-f", "mp3", "-i", "pipe:0",
            "-f", "s16le", "-acodec", "pcm_s16le",
            "-ac", "1", "-ar", "24000", "pipe:1",
        ],
        input=bytes(audio),
        capture_output=True,
        timeout=30,
    )

    print("FFmpeg exit code:", result.returncode)
    print("Decoded PCM bytes:", len(result.stdout))
    print("FFmpeg error:", result.stderr.decode(errors="replace")[:1000])

    if result.returncode != 0 or not result.stdout:
        raise RuntimeError("FFmpeg failed to decode Emma's audio.")

    pcm = np.frombuffer(result.stdout, dtype=np.int16)
    print("Playing Emma test audio...")
    sd.play(pcm, samplerate=24000)
    sd.wait()
    print("Playback finished.")


if __name__ == "__main__":
    asyncio.run(main())
