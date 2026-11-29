"""Biometric speaker verification separated strictly from speech recognition."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
from math import gcd
from pathlib import Path
import time
from typing import Any, Sequence

import numpy as np
from scipy.fft import dct
from scipy.signal import resample_poly


TARGET_SAMPLE_RATE = 16000
FRAME_SECONDS = 0.025
HOP_SECONDS = 0.010
NUM_MEL_FILTERS = 26
NUM_MFCC = 20
MIN_VOICED_FRAMES = 25
HIGH_CONFIDENCE_MIN_FRAMES = 35


@dataclass
class VoiceprintFeatures:
    """Extracted acoustic speaker voiceprint and quality diagnostics."""

    vector: np.ndarray
    quality_ok: bool
    voiced_frames: int
    active_seconds: float
    rms: float
    reason: str = ""


@dataclass
class VoiceVerificationResult:
    """Outcome of speaker enrollment or verification."""

    authenticated: bool
    confidence: float
    reason: str
    quality_ok: bool
    adapted: bool = False
    locked_out: bool = False
    remaining_lockout_seconds: float = 0.0
    method: str = "voiceprint"


@dataclass
class SpeakerProfile:
    """Stored biometric speaker profile (mean L2-normalized embedding)."""

    speaker_name: str
    embedding: list[float]
    sample_count: int = 1
    verify_threshold: float = 0.80
    adapt_threshold: float = 0.90
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SpeakerProfile":
        return cls(
            speaker_name=str(data.get("speaker_name", "primary")),
            embedding=[float(v) for v in data.get("embedding", [])],
            sample_count=int(data.get("sample_count", 1)),
            verify_threshold=float(data.get("verify_threshold", 0.80)),
            adapt_threshold=float(data.get("adapt_threshold", 0.90)),
            created_at=float(data.get("created_at", time.time())),
            updated_at=float(data.get("updated_at", time.time())),
        )


def _hz_to_mel(hz: np.ndarray | float) -> np.ndarray | float:
    return 2595.0 * np.log10(1.0 + np.asarray(hz, dtype=np.float64) / 700.0)


def _mel_to_hz(mel: np.ndarray | float) -> np.ndarray | float:
    return 700.0 * (10.0 ** (np.asarray(mel, dtype=np.float64) / 2595.0) - 1.0)


class VoiceprintFeatureExtractor:
    """Extracts L2-normalized MFCC + pitch acoustic embeddings from raw waveforms."""

    def __init__(self, target_sample_rate: int = TARGET_SAMPLE_RATE) -> None:
        self.target_sample_rate = target_sample_rate
        self.frame_len = int(target_sample_rate * FRAME_SECONDS)  # 400
        self.hop_len = int(target_sample_rate * HOP_SECONDS)      # 160
        self.n_fft = 512
        self._mel_bank = self._build_mel_filterbank(
            sample_rate=target_sample_rate,
            n_fft=self.n_fft,
            n_filters=NUM_MEL_FILTERS,
        )

    @staticmethod
    def _build_mel_filterbank(sample_rate: int, n_fft: int, n_filters: int) -> np.ndarray:
        low_mel = float(_hz_to_mel(80.0))
        high_mel = float(_hz_to_mel(min(7600.0, sample_rate / 2.0)))
        mel_points = np.linspace(low_mel, high_mel, n_filters + 2)
        hz_points = _mel_to_hz(mel_points)
        bins = np.floor((n_fft + 1) * hz_points / sample_rate).astype(int)

        fbank = np.zeros((n_filters, n_fft // 2 + 1), dtype=np.float64)
        for m in range(1, n_filters + 1):
            f_left, f_center, f_right = bins[m - 1], bins[m], bins[m + 1]
            f_center = max(f_center, f_left + 1)
            f_right = max(f_right, f_center + 1)
            for k in range(f_left, min(f_center, fbank.shape[1])):
                fbank[m - 1, k] = (k - f_left) / float(f_center - f_left)
            for k in range(f_center, min(f_right, fbank.shape[1])):
                fbank[m - 1, k] = (f_right - k) / float(f_right - f_center)
        return fbank

    def normalize_audio(self, audio: Any, sample_rate: int = TARGET_SAMPLE_RATE) -> np.ndarray:
        """Convert audio samples into 1D float32 mono waveform at target sample rate."""
        if audio is None:
            return np.array([], dtype=np.float32)
        arr = np.asarray(audio)
        if arr.size == 0:
            return np.array([], dtype=np.float32)
        if arr.ndim > 1:
            arr = arr.mean(axis=-1)
        if np.issubdtype(arr.dtype, np.integer):
            arr = arr.astype(np.float32) / 32768.0
        else:
            arr = arr.astype(np.float32)
        if not np.all(np.isfinite(arr)):
            arr = np.nan_to_num(arr, nan=0.0, posinf=0.0, neginf=0.0)
        if sample_rate != self.target_sample_rate and sample_rate > 0 and arr.size > 16:
            common = gcd(int(sample_rate), self.target_sample_rate)
            arr = resample_poly(
                arr,
                self.target_sample_rate // common,
                int(sample_rate) // common,
            ).astype(np.float32)
        return arr

    def extract(self, audio: Any, sample_rate: int = TARGET_SAMPLE_RATE) -> VoiceprintFeatures:
        """Extract acoustic voiceprint embedding and validate recording quality."""
        samples = self.normalize_audio(audio, sample_rate=sample_rate)
        if samples.size < self.frame_len * MIN_VOICED_FRAMES // 2:
            return VoiceprintFeatures(
                vector=np.array([], dtype=np.float32),
                quality_ok=False,
                voiced_frames=0,
                active_seconds=0.0,
                rms=0.0,
                reason="Audio recording is too short for speaker verification.",
            )

        peak = float(np.max(np.abs(samples)))
        overall_rms = float(np.sqrt(np.mean(np.square(samples))))
        if peak < 0.01 or overall_rms < 0.004:
            return VoiceprintFeatures(
                vector=np.array([], dtype=np.float32),
                quality_ok=False,
                voiced_frames=0,
                active_seconds=0.0,
                rms=overall_rms,
                reason="Audio signal is too quiet or silent.",
            )

        # Normalize peak slightly below 1.0 to avoid volume bias before framing
        if peak > 0:
            samples = (samples / peak) * 0.9

        # Pre-emphasis emphasizes vocal tract resonances
        emphasized = np.append(samples[0], samples[1:] - 0.97 * samples[:-1])

        num_frames = 1 + (emphasized.size - self.frame_len) // self.hop_len
        if num_frames < MIN_VOICED_FRAMES:
            return VoiceprintFeatures(
                vector=np.array([], dtype=np.float32),
                quality_ok=False,
                voiced_frames=0,
                active_seconds=0.0,
                rms=overall_rms,
                reason="Insufficient audio frames for voiceprint extraction.",
            )

        indices = (
            np.arange(self.frame_len)[None, :]
            + np.arange(num_frames)[:, None] * self.hop_len
        )
        frames = emphasized[indices]
        raw_frames = samples[indices]

        frame_rms = np.sqrt(np.mean(np.square(raw_frames), axis=1))
        peak_frame_rms = float(np.max(frame_rms))
        gate = max(0.015, 0.18 * peak_frame_rms)
        voiced_mask = frame_rms >= gate
        voiced_count = int(np.sum(voiced_mask))
        active_seconds = voiced_count * HOP_SECONDS

        if voiced_count < MIN_VOICED_FRAMES:
            return VoiceprintFeatures(
                vector=np.array([], dtype=np.float32),
                quality_ok=False,
                voiced_frames=voiced_count,
                active_seconds=active_seconds,
                rms=overall_rms,
                reason="Not enough active speech for reliable speaker verification.",
            )

        voiced_frames = frames[voiced_mask] * np.hamming(self.frame_len)[None, :]
        power_spec = (np.abs(np.fft.rfft(voiced_frames, n=self.n_fft)) ** 2) / self.n_fft
        mel_energies = np.dot(power_spec, self._mel_bank.T)
        log_mel = np.log(np.maximum(mel_energies, 1e-10))
        mfcc = dct(log_mel, type=2, axis=1, norm="ortho")[:, :NUM_MFCC]

        # Exclude c0 (loudness); retain vocal tract timbre coefficients c1..c19
        timbre = mfcc[:, 1:]
        mfcc_mean = np.mean(timbre, axis=0)
        mfcc_std = np.std(timbre, axis=0)

        # Reject unvarying tones / synthetic flat white noise with zero formant dynamics?
        # Keep pure spectral timbre + normalized autocorrelation pitch statistics
        pitch_hz = self._estimate_pitch(raw_frames[voiced_mask], self.target_sample_rate)
        pitch_feat = np.array(
            [
                (pitch_hz - 160.0) / 80.0 if pitch_hz > 0 else 0.0,
                float(np.mean(power_spec[:, :32]) / (np.mean(power_spec) + 1e-9)),
            ],
            dtype=np.float64,
        )

        # Combine timbre mean (dominant weight), variability, and pitch/low-band contour
        embedding = np.concatenate([mfcc_mean * 1.6, mfcc_std * 0.6, pitch_feat * 1.2]).astype(
            np.float32
        )
        norm = float(np.linalg.norm(embedding))
        if norm <= 1e-8 or not np.all(np.isfinite(embedding)):
            return VoiceprintFeatures(
                vector=np.array([], dtype=np.float32),
                quality_ok=False,
                voiced_frames=voiced_count,
                active_seconds=active_seconds,
                rms=overall_rms,
                reason="Could not compute valid acoustic voiceprint.",
            )

        return VoiceprintFeatures(
            vector=(embedding / norm).astype(np.float32),
            quality_ok=True,
            voiced_frames=voiced_count,
            active_seconds=active_seconds,
            rms=overall_rms,
        )

    @staticmethod
    def _estimate_pitch(voiced_frames: np.ndarray, sample_rate: int) -> float:
        min_lag = max(1, int(sample_rate / 360.0))  # 360 Hz max f0
        max_lag = min(voiced_frames.shape[1] - 1, int(sample_rate / 70.0))  # 70 Hz min f0
        if max_lag <= min_lag:
            return 0.0

        f0_estimates = []
        for frame in voiced_frames[:40]:
            centered = frame - np.mean(frame)
            energy = float(np.dot(centered, centered))
            if energy <= 1e-8:
                continue
            corr = np.correlate(centered, centered, mode="full")
            half = corr[len(centered) - 1 :]
            segment = half[min_lag : max_lag + 1]
            if segment.size == 0:
                continue
            peak_idx = int(np.argmax(segment))
            if segment[peak_idx] > 0.25 * energy:
                f0_estimates.append(float(sample_rate) / float(min_lag + peak_idx))

        if not f0_estimates:
            return 0.0
        return float(np.median(f0_estimates))


class SpeakerVerifier:
    """Biometric voice verification with lockout protection and gated adaptation."""

    DEFAULT_STORAGE_PATH = Path("data") / "voice_profile.json"
    DEFAULT_VERIFY_THRESHOLD = 0.80
    DEFAULT_ADAPT_THRESHOLD = 0.90
    DEFAULT_MAX_ATTEMPTS = 5
    DEFAULT_LOCKOUT_SECONDS = 60.0

    def __init__(
        self,
        storage_path: str | Path | None = None,
        verify_threshold: float = DEFAULT_VERIFY_THRESHOLD,
        adapt_threshold: float = DEFAULT_ADAPT_THRESHOLD,
        max_attempts: int = DEFAULT_MAX_ATTEMPTS,
        lockout_duration_seconds: float = DEFAULT_LOCKOUT_SECONDS,
        extractor: VoiceprintFeatureExtractor | None = None,
    ) -> None:
        self.storage_path = Path(storage_path) if storage_path else self.DEFAULT_STORAGE_PATH
        self.verify_threshold = float(verify_threshold)
        self.adapt_threshold = float(adapt_threshold)
        self.max_attempts = int(max_attempts)
        self.lockout_duration_seconds = float(lockout_duration_seconds)
        self.extractor = extractor or VoiceprintFeatureExtractor()

        self._profile: SpeakerProfile | None = None
        self.failed_attempts = 0
        self.locked_until = 0.0
        self.last_confidence = 0.0
        self.last_authenticated = False
        self._load()

    @property
    def is_enrolled(self) -> bool:
        return self._profile is not None and len(self._profile.embedding) > 0

    @property
    def profile(self) -> SpeakerProfile | None:
        return self._profile

    def is_locked_out(self) -> bool:
        if self.locked_until > time.time():
            return True
        if self.locked_until > 0.0 and time.time() >= self.locked_until:
            self.locked_until = 0.0
            self.failed_attempts = 0
        return False

    def remaining_lockout_seconds(self) -> float:
        now = time.time()
        if self.locked_until > now:
            return round(self.locked_until - now, 1)
        return 0.0

    def reset_lockout(self) -> None:
        self.failed_attempts = 0
        self.locked_until = 0.0
        if self._profile is not None:
            self._save()

    def _load(self) -> None:
        if not self.storage_path.is_file():
            self._profile = None
            return
        try:
            raw = json.loads(self.storage_path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                return
            prof_data = raw.get("profile")
            if isinstance(prof_data, dict) and prof_data.get("embedding"):
                self._profile = SpeakerProfile.from_dict(prof_data)
            self.failed_attempts = int(raw.get("failed_attempts", 0))
            self.locked_until = float(raw.get("locked_until", 0.0))
        except Exception:
            self._profile = None

    def _save(self) -> None:
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = self.storage_path.with_suffix(".tmp")
        payload = {
            "profile": self._profile.to_dict() if self._profile is not None else None,
            "failed_attempts": self.failed_attempts,
            "locked_until": self.locked_until,
        }
        temp_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        temp_path.replace(self.storage_path)

    def _record_failure(self) -> None:
        self.failed_attempts += 1
        if self.failed_attempts >= self.max_attempts:
            self.locked_until = time.time() + self.lockout_duration_seconds
        if self.storage_path.exists() or self._profile is not None:
            self._save()

    def enroll(
        self,
        samples: np.ndarray | Sequence[np.ndarray],
        speaker_name: str = "primary",
        sample_rate: int = TARGET_SAMPLE_RATE,
    ) -> VoiceVerificationResult:
        """Enroll a trusted speaker voiceprint from one or more quality audio recordings."""
        if isinstance(samples, np.ndarray):
            sample_list = [samples]
        else:
            sample_list = list(samples)

        if not sample_list:
            return VoiceVerificationResult(
                authenticated=False,
                confidence=0.0,
                reason="At least one audio sample is required for enrollment.",
                quality_ok=False,
            )

        vectors: list[np.ndarray] = []
        for idx, sample in enumerate(sample_list):
            feat = self.extractor.extract(sample, sample_rate=sample_rate)
            if not feat.quality_ok:
                # Never overwrite an existing profile when enrollment input is invalid/noisy
                return VoiceVerificationResult(
                    authenticated=False,
                    confidence=0.0,
                    reason=f"Enrollment sample {idx + 1} rejected: {feat.reason}",
                    quality_ok=False,
                )
            vectors.append(feat.vector)

        centroid = np.mean(np.stack(vectors, axis=0), axis=0)
        norm = float(np.linalg.norm(centroid))
        if norm <= 1e-8:
            return VoiceVerificationResult(
                authenticated=False,
                confidence=0.0,
                reason="Enrollment produced an invalid zero voiceprint.",
                quality_ok=False,
            )
        centroid = centroid / norm

        now = time.time()
        self._profile = SpeakerProfile(
            speaker_name=speaker_name.strip() or "primary",
            embedding=[float(x) for x in centroid.tolist()],
            sample_count=len(vectors),
            verify_threshold=self.verify_threshold,
            adapt_threshold=self.adapt_threshold,
            created_at=now,
            updated_at=now,
        )
        self.failed_attempts = 0
        self.locked_until = 0.0
        self.last_confidence = 1.0
        self.last_authenticated = True
        self._save()

        return VoiceVerificationResult(
            authenticated=True,
            confidence=1.0,
            reason=f"Enrolled voice profile for '{self._profile.speaker_name}' ({len(vectors)} sample(s)).",
            quality_ok=True,
        )

    def verify(
        self,
        audio: Any,
        sample_rate: int = TARGET_SAMPLE_RATE,
        adapt: bool = True,
    ) -> VoiceVerificationResult:
        """Verify candidate audio against enrolled speaker profile; adapt only on high confidence."""
        if not self.is_enrolled or self._profile is None:
            self.last_confidence = 0.0
            self.last_authenticated = False
            return VoiceVerificationResult(
                authenticated=False,
                confidence=0.0,
                reason="No speaker voice profile is enrolled.",
                quality_ok=False,
            )

        if self.is_locked_out():
            rem = self.remaining_lockout_seconds()
            self.last_confidence = 0.0
            self.last_authenticated = False
            return VoiceVerificationResult(
                authenticated=False,
                confidence=0.0,
                reason=f"Voice verification locked out. Try again in {rem}s or use PIN fallback.",
                quality_ok=False,
                locked_out=True,
                remaining_lockout_seconds=rem,
            )

        feat = self.extractor.extract(audio, sample_rate=sample_rate)
        if not feat.quality_ok:
            # Bad recording: fail safely and NEVER adapt profile
            self._record_failure()
            self.last_confidence = 0.0
            self.last_authenticated = False
            return VoiceVerificationResult(
                authenticated=False,
                confidence=0.0,
                reason=feat.reason,
                quality_ok=False,
                adapted=False,
                locked_out=self.is_locked_out(),
                remaining_lockout_seconds=self.remaining_lockout_seconds(),
            )

        enrolled_vec = np.asarray(self._profile.embedding, dtype=np.float32)
        if enrolled_vec.shape != feat.vector.shape:
            self.last_confidence = 0.0
            self.last_authenticated = False
            return VoiceVerificationResult(
                authenticated=False,
                confidence=0.0,
                reason="Enrolled voice profile dimension mismatch.",
                quality_ok=False,
            )

        cosine = float(np.dot(enrolled_vec, feat.vector))
        confidence = round(max(0.0, min(1.0, cosine)), 4)
        self.last_confidence = confidence

        if confidence >= self.verify_threshold:
            self.failed_attempts = 0
            self.locked_until = 0.0
            self.last_authenticated = True
            adapted = False

            # Only adapt on genuinely high-confidence, well-formed sessions
            if (
                adapt
                and confidence >= self.adapt_threshold
                and feat.voiced_frames >= HIGH_CONFIDENCE_MIN_FRAMES
            ):
                updated = (0.92 * enrolled_vec) + (0.08 * feat.vector)
                norm = float(np.linalg.norm(updated))
                if norm > 1e-8:
                    self._profile.embedding = [float(x) for x in (updated / norm).tolist()]
                    self._profile.sample_count += 1
                    self._profile.updated_at = time.time()
                    adapted = True
            self._save()

            return VoiceVerificationResult(
                authenticated=True,
                confidence=confidence,
                reason=f"Speaker '{self._profile.speaker_name}' verified (confidence={confidence:.2f}).",
                quality_ok=True,
                adapted=adapted,
            )

        self.last_authenticated = False
        self._record_failure()
        return VoiceVerificationResult(
            authenticated=False,
            confidence=confidence,
            reason=f"Voice mismatch (confidence={confidence:.2f} < threshold={self.verify_threshold:.2f}).",
            quality_ok=True,
            adapted=False,
            locked_out=self.is_locked_out(),
            remaining_lockout_seconds=self.remaining_lockout_seconds(),
        )

    def clear_profile(self) -> bool:
        """Delete enrolled speaker voice profile."""
        had_profile = self.is_enrolled
        self._profile = None
        self.failed_attempts = 0
        self.locked_until = 0.0
        self.last_confidence = 0.0
        self.last_authenticated = False
        if self.storage_path.exists():
            try:
                self.storage_path.unlink(missing_ok=True)
            except OSError:
                pass
        return had_profile

    def status(self) -> dict[str, Any]:
        """Return safe inspection snapshot of speaker verification status."""
        return {
            "enrolled": self.is_enrolled,
            "speaker_name": self._profile.speaker_name if self._profile else None,
            "sample_count": self._profile.sample_count if self._profile else 0,
            "verify_threshold": self.verify_threshold,
            "adapt_threshold": self.adapt_threshold,
            "locked_out": self.is_locked_out(),
            "remaining_lockout_seconds": self.remaining_lockout_seconds(),
            "failed_attempts": self.failed_attempts,
            "last_confidence": self.last_confidence,
            "last_authenticated": self.last_authenticated,
        }

