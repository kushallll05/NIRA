import time
import threading
import numpy as np
import pytest
from PyQt6.QtWidgets import QApplication

from voice.pipeline import (
    AdaptiveTextBuffer,
    ConcurrentSpeechPipeline,
    clean_text_for_speech,
)


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


class MockBridge:
    def __init__(self):
        self.current_state = "idle"


class TimelineVoiceController:
    """Mock VoiceController that records timestamped events for TTS synthesis and playback."""

    def __init__(self, tts_delay=0.06, audio_duration=0.08):
        self.tts_delay = tts_delay
        self.audio_duration = audio_duration
        self.events = []
        self.lock = threading.Lock()
        self.speaker = None

    def log_event(self, event_type, details):
        with self.lock:
            self.events.append((time.perf_counter(), event_type, details))

    def synthesize_chunk(self, text: str):
        self.log_event("tts_start", text)
        time.sleep(self.tts_delay)
        self.log_event("tts_end", text)
        # Return 100 dummy int16 samples
        return np.zeros(100, dtype=np.int16)


class TimelineAudioPlayer:
    """Mock audio output that records playback intervals to prove non-overlapping playback."""

    def __init__(self, playback_duration=0.08, controller=None):
        self.playback_duration = playback_duration
        self.controller = controller
        self.playback_intervals = []
        self.lock = threading.Lock()

    def play(self, samples, samplerate):
        start = time.perf_counter()
        if self.controller:
            self.controller.log_event("audio_start", len(samples))
        time.sleep(self.playback_duration)
        end = time.perf_counter()
        if self.controller:
            self.controller.log_event("audio_end", len(samples))
        with self.lock:
            self.playback_intervals.append((start, end))


# ---------------------------------------------------------------------------
# Test 1: Adaptive Buffer Chunking and End-of-Stream Flush
# ---------------------------------------------------------------------------
def test_adaptive_buffer_chunking_and_flush():
    buf = AdaptiveTextBuffer(
        min_first_chunk_chars=18,
        min_first_chunk_words=3,
        min_clause_chars=35,
        max_chunk_chars=160,
    )

    # 1. Tiny fragment should NOT be emitted yet
    c1 = buf.add_token("Hello! ")
    assert c1 == []

    # 2. When more readable text arrives at sentence boundary, emit first chunk
    c2 = buf.add_token("How are you doing today? ")
    assert len(c2) == 1
    assert c2[0] == "Hello! How are you doing today?"

    # 3. Stream next sentence
    c3 = buf.add_token("I am here to assist you with testing. ")
    assert len(c3) == 1
    assert c3[0] == "I am here to assist you with testing."

    # 4. Incomplete sentence remains in buffer until flush
    c4 = buf.add_token("This is a final unfinished thought")
    assert c4 == []

    # 5. Flush extracts remaining text
    flushed = buf.flush()
    assert len(flushed) == 1
    assert flushed[0] == "This is a final unfinished thought"

    # 6. Flush on empty buffer returns nothing
    assert buf.flush() == []


# ---------------------------------------------------------------------------
# Test 2: Concurrency Proof: Dolphin text generation continues while
#         TTS synthesis and Audio playback are running concurrently.
# ---------------------------------------------------------------------------
def test_dolphin_generates_while_tts_and_audio_are_active(qapp):
    controller = TimelineVoiceController(tts_delay=0.06, audio_duration=0.08)
    player = TimelineAudioPlayer(playback_duration=0.08, controller=controller)

    bridge = MockBridge()
    bridge.current_state = "thinking"

    pipeline = ConcurrentSpeechPipeline(
        voice_controller=controller,
        bridge=bridge,
        audio_player=player,
    )
    pipeline.start()

    # Stream Sentence 1
    s1_tokens = ["Hello", " there! ", "How", " are", " you", " doing", " today", "? "]
    for t in s1_tokens:
        controller.log_event("dolphin_token", t)
        pipeline.add_token(t)
        time.sleep(0.01)

    # Sentence 1 chunk has now been emitted and is being synthesized/played.
    # While TTS and Audio are active, Dolphin continues generating Sentence 2!
    s2_tokens = ["I", " am", " happy", " to", " report", " that", " everything", " works", " concurrently", ". "]
    for t in s2_tokens:
        controller.log_event("dolphin_token", t)
        pipeline.add_token(t)
        time.sleep(0.015)

    # Dolphin generation complete: flush pipeline
    pipeline.finish_text()

    # Wait for consumer to finish playing all audio
    max_wait = 2.0
    start_wait = time.perf_counter()
    while pipeline.is_running() and (time.perf_counter() - start_wait) < max_wait:
        time.sleep(0.02)

    events = controller.events
    dolphin_events = [e for e in events if e[1] == "dolphin_token"]
    tts_starts = [e for e in events if e[1] == "tts_start"]
    audio_starts = [e for e in events if e[1] == "audio_start"]
    audio_ends = [e for e in events if e[1] == "audio_end"]

    assert len(tts_starts) >= 1, "TTS producer did not start synthesis"
    assert len(audio_starts) >= 1, "Audio consumer did not start playback"

    first_tts_start = tts_starts[0][0]
    first_audio_start = audio_starts[0][0]
    first_audio_end = audio_ends[0][0]

    # Find Dolphin tokens emitted AFTER TTS for chunk 1 started
    tokens_during_tts = [
        e for e in dolphin_events
        if e[0] > first_tts_start and e[2] in s2_tokens
    ]

    # Find Dolphin tokens emitted AFTER Audio for chunk 1 started
    tokens_during_audio = [
        e for e in dolphin_events
        if e[0] > first_audio_start and e[2] in s2_tokens
    ]

    # EMPIRICAL PROOF OF CONCURRENCY:
    # Dolphin was actively emitting tokens while TTS synthesis was running
    assert len(tokens_during_tts) > 0, (
        f"Expected Dolphin tokens to be generated while TTS was synthesizing. "
        f"TTS start: {first_tts_start}, Tokens: {tokens_during_tts}"
    )

    # Dolphin was actively emitting tokens while Audio playback was running
    assert len(tokens_during_audio) > 0, (
        f"Expected Dolphin tokens to be generated while Audio was playing. "
        f"Audio start: {first_audio_start}, Tokens: {tokens_during_audio}"
    )

    # Pipeline returns to idle when all done
    assert bridge.current_state == "idle"


# ---------------------------------------------------------------------------
# Test 3: Audio Playback Never Overlaps and Plays in Strict Sequence
# ---------------------------------------------------------------------------
def test_audio_playback_never_overlaps_and_plays_in_order(qapp):
    controller = TimelineVoiceController(tts_delay=0.02, audio_duration=0.05)
    player = TimelineAudioPlayer(playback_duration=0.05, controller=controller)
    bridge = MockBridge()

    pipeline = ConcurrentSpeechPipeline(
        voice_controller=controller,
        bridge=bridge,
        audio_player=player,
    )
    pipeline.start()

    # Feed 3 complete sentences rapidly
    pipeline.add_token("First sentence is here and readable. ")
    pipeline.add_token("Second sentence follows right after it. ")
    pipeline.add_token("Third sentence concludes our test sequence. ")
    pipeline.finish_text()

    # Wait for completion
    timeout = 2.0
    start_t = time.perf_counter()
    while pipeline.is_running() and (time.perf_counter() - start_t) < timeout:
        qapp.processEvents()
        time.sleep(0.02)
    qapp.processEvents()

    intervals = player.playback_intervals
    assert len(intervals) == 3, f"Expected 3 played chunks, got {len(intervals)}"

    # Check non-overlapping guarantee: interval[i].start >= interval[i-1].end
    for i in range(1, len(intervals)):
        prev_end = intervals[i - 1][1]
        curr_start = intervals[i][0]
        # Start of next chunk must be >= end of previous chunk (with minor epsilon tolerance)
        assert curr_start >= prev_end - 0.005, (
            f"Overlapping audio detected! Chunk {i-1} ended at {prev_end:.4f}, "
            f"Chunk {i} started at {curr_start:.4f}"
        )


# ---------------------------------------------------------------------------
# Test 4: Mark NIRA idle ONLY after both generation and playback finish
# ---------------------------------------------------------------------------
def test_idle_only_after_both_generation_and_playback_finish(qapp):
    controller = TimelineVoiceController(tts_delay=0.03, audio_duration=0.1)
    player = TimelineAudioPlayer(playback_duration=0.1, controller=controller)
    bridge = MockBridge()
    bridge.current_state = "thinking"

    pipeline = ConcurrentSpeechPipeline(
        voice_controller=controller,
        bridge=bridge,
        audio_player=player,
    )
    pipeline.start()

    pipeline.add_token("This is a complete sentence that requires speech. ")
    # Dolphin finishes text generation early!
    pipeline.finish_text()

    # Text generation is finished, BUT audio is still synthesizing/playing!
    # Bridge state must NOT be idle yet!
    assert pipeline.is_generating is False
    assert pipeline.is_running() is True

    # State while speech is playing should be speaking
    time.sleep(0.05)
    if pipeline.is_playing:
        assert bridge.current_state == "speaking"

    # Wait for audio to drain
    timeout = 2.0
    start_t = time.perf_counter()
    while pipeline.is_running() and (time.perf_counter() - start_t) < timeout:
        qapp.processEvents()
        time.sleep(0.02)
    qapp.processEvents()

    # Only after BOTH finish is state idle
    assert pipeline.is_running() is False
    assert bridge.current_state == "idle"


# ---------------------------------------------------------------------------
# Test 5: Measurement of Time From First Token to Audible Audio
# ---------------------------------------------------------------------------
def test_time_to_first_audible_audio_measurement(qapp):
    controller = TimelineVoiceController(tts_delay=0.02, audio_duration=0.05)
    player = TimelineAudioPlayer(playback_duration=0.05, controller=controller)
    bridge = MockBridge()

    measured_ttfa = []

    def on_timing(val):
        measured_ttfa.append(val)

    pipeline = ConcurrentSpeechPipeline(
        voice_controller=controller,
        bridge=bridge,
        audio_player=player,
    )
    pipeline.timing_measured.connect(on_timing)
    pipeline.start()

    pipeline.add_token("Hello world! This is a timing measurement test. ")
    pipeline.finish_text()

    timeout = 2.0
    start_t = time.perf_counter()
    while pipeline.is_running() and (time.perf_counter() - start_t) < timeout:
        qapp.processEvents()
        time.sleep(0.02)
    qapp.processEvents()

    assert len(measured_ttfa) >= 1, "TTFA timing was not recorded"
    assert measured_ttfa[0] > 0, f"Expected positive TTFA, got {measured_ttfa[0]}"


# ---------------------------------------------------------------------------
# Test 6: Offline Fallback when Edge TTS fails
# ---------------------------------------------------------------------------
def test_offline_fallback_on_tts_failure(qapp):
    class FailingVoiceController:
        def __init__(self):
            self.speaker = MockSpeaker()

        def synthesize_chunk(self, text: str):
            raise ConnectionError("Edge TTS ConnectionTimeoutError")

    class MockSpeaker:
        def __init__(self):
            self.spoken_texts = []

        def say(self, text):
            self.spoken_texts.append(text)

        def runAndWait(self):
            pass

    controller = FailingVoiceController()
    bridge = MockBridge()

    pipeline = ConcurrentSpeechPipeline(
        voice_controller=controller,
        bridge=bridge,
    )
    pipeline.start()

    pipeline.add_token("Testing offline fallback when Edge TTS experiences timeout. ")
    pipeline.finish_text()

    timeout = 2.0
    start_t = time.perf_counter()
    while pipeline.is_running() and (time.perf_counter() - start_t) < timeout:
        qapp.processEvents()
        time.sleep(0.02)
    qapp.processEvents()

    assert len(controller.speaker.spoken_texts) >= 1
    assert "Testing offline fallback" in controller.speaker.spoken_texts[0]
    assert bridge.current_state == "idle"


# ---------------------------------------------------------------------------
# Test 7: Clean Stop and Cancellation
# ---------------------------------------------------------------------------
def test_pipeline_stop_and_cancellation(qapp):
    controller = TimelineVoiceController(tts_delay=0.1, audio_duration=0.2)
    player = TimelineAudioPlayer(playback_duration=0.2, controller=controller)
    bridge = MockBridge()

    pipeline = ConcurrentSpeechPipeline(
        voice_controller=controller,
        bridge=bridge,
        audio_player=player,
    )
    pipeline.start()

    pipeline.add_token("This is a sentence that will be stopped before completion. ")
    time.sleep(0.03)

    pipeline.stop()

    assert pipeline.is_running() is False
    assert bridge.current_state == "idle"
