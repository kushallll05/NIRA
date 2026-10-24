
import asyncio
import time
import edge_tts


async def main():
    text = "Hello! This is Emma testing the NIRA voice system."
    voice = "en-US-EmmaMultilingualNeural"

    start = time.perf_counter()
    first_audio_time = None
    audio_chunks = 0
    total_audio_bytes = 0

    communicate = edge_tts.Communicate(text, voice)

    try:
        async for chunk in communicate.stream():
            if chunk.get("type") != "audio":
                continue

            data = chunk.get("data", b"")
            if not data:
                continue

            audio_chunks += 1
            total_audio_bytes += len(data)

            if first_audio_time is None:
                first_audio_time = time.perf_counter() - start
                print(
                    f"First audio received: {first_audio_time:.2f}s"
                )

        print(f"Stream completed: {time.perf_counter() - start:.2f}s")
        print(f"Audio chunks: {audio_chunks}")
        print(f"Total audio bytes: {total_audio_bytes}")

    except Exception as exc:
        print(f"Edge TTS test failed: {type(exc).__name__}: {exc}")


if __name__ == "__main__":
    asyncio.run(main())
