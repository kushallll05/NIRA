"""Permission-gated on-demand camera capture for NIRA Phase 12."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import re
import subprocess

from guardian.boundary.trust import TrustBoundary
from perception.permissions import PerceptionModality, PerceptionPermissionGate
from perception.vision import VisionConnector


@dataclass
class CameraFrameResult:
    success: bool
    device_name: str = ""
    width: int = 0
    height: int = 0
    png_bytes: bytes = b""
    saved_path: str = ""
    analysis: str = ""
    used_vlm: bool = False
    vision_model: str = ""
    error: str = ""
    timestamp: str = ""


class CameraPerception:
    """Handles explicit, temporary camera access and single-frame snapshots."""

    def __init__(
        self,
        permission_gate: PerceptionPermissionGate,
        save_dir: str | Path = "data/perception/camera",
        trust_boundary: TrustBoundary | None = None,
        vision_connector: VisionConnector | None = None,
    ) -> None:
        self.permission_gate = permission_gate
        self.save_dir = Path(save_dir)
        self.trust_boundary = trust_boundary or TrustBoundary()
        self.vision_connector = vision_connector

    def _require_permission(self) -> None:
        if not self.permission_gate.is_allowed(PerceptionModality.CAMERA):
            raise PermissionError(
                "Camera access is OFF. Grant temporary camera permission before capturing."
            )

    @staticmethod
    def list_devices() -> list[str]:
        """List available DirectShow video capture devices via FFmpeg if present."""
        try:
            import imageio_ffmpeg

            ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
            proc = subprocess.run(
                [ffmpeg, "-hide_banner", "-list_devices", "true", "-f", "dshow", "-i", "dummy"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            output = (proc.stdout or "") + "\n" + (proc.stderr or "")
            devices: list[str] = []
            for line in output.splitlines():
                if "(video)" in line.lower():
                    m = re.search(r'"([^"]+)"', line)
                    if m:
                        devices.append(m.group(1))
            return devices
        except Exception:
            return []

    def capture_frame(
        self,
        device_index: int = 0,
        save_to_disk: bool = False,
    ) -> CameraFrameResult:
        """Capture a single frame from an available webcam when camera access is granted."""
        try:
            self._require_permission()
        except PermissionError as exc:
            return CameraFrameResult(success=False, error=str(exc))

        # 1. Optional OpenCV path if cv2 is installed
        try:
            import cv2  # type: ignore

            cap = cv2.VideoCapture(device_index)
            try:
                if cap.isOpened():
                    ok, frame = cap.read()
                    if ok and frame is not None:
                        h, w = frame.shape[:2]
                        ok_enc, buf = cv2.imencode(".png", frame)
                        if ok_enc:
                            png_bytes = bytes(buf)
                            saved_path = self._maybe_save(png_bytes, save_to_disk)
                            return CameraFrameResult(
                                success=True,
                                device_name=f"cv2:{device_index}",
                                width=w,
                                height=h,
                                png_bytes=png_bytes,
                                saved_path=saved_path,
                                timestamp=datetime.now(timezone.utc).isoformat(),
                            )
            finally:
                cap.release()
        except ImportError:
            pass
        except Exception:
            pass

        # 2. FFmpeg DirectShow single-frame snapshot fallback
        devices = self.list_devices()
        if not devices or device_index >= len(devices):
            return CameraFrameResult(
                success=False,
                error="No camera capture device found or device index unavailable.",
            )

        dev_name = devices[device_index]
        try:
            import imageio_ffmpeg

            ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
            proc = subprocess.run(
                [
                    ffmpeg,
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-f",
                    "dshow",
                    "-i",
                    f"video={dev_name}",
                    "-frames:v",
                    "1",
                    "-f",
                    "image2pipe",
                    "-vcodec",
                    "png",
                    "pipe:1",
                ],
                capture_output=True,
                timeout=8,
            )
            if proc.returncode == 0 and proc.stdout:
                png_bytes = proc.stdout
                saved_path = self._maybe_save(png_bytes, save_to_disk)
                return CameraFrameResult(
                    success=True,
                    device_name=dev_name,
                    png_bytes=png_bytes,
                    saved_path=saved_path,
                    timestamp=datetime.now(timezone.utc).isoformat(),
                )
            err = (proc.stderr or b"").decode(errors="replace").strip()
            return CameraFrameResult(
                success=False,
                device_name=dev_name,
                error=f"Camera capture failed: {err or 'no frame returned'}",
            )
        except Exception as exc:
            return CameraFrameResult(
                success=False,
                device_name=dev_name,
                error=f"Camera capture failed: {exc}",
            )

    def analyze_frame(
        self,
        question: str = "Describe what you see in this camera image.",
        device_index: int = 0,
        save_to_disk: bool = False,
        model: Any | None = None,
        vision_connector: VisionConnector | None = None,
    ) -> CameraFrameResult:
        """Capture a webcam frame under camera permission and inspect it with the VLM connector."""
        cap = self.capture_frame(
            device_index=device_index,
            save_to_disk=save_to_disk,
        )
        if not cap.success:
            return cap

        connector = VisionConnector.for_analysis(
            connector=vision_connector or self.vision_connector,
            model=model,
            trust_boundary=self.trust_boundary,
        )
        if connector is None:
            cap.success = False
            cap.error = (
                "No multimodal vision model configured for camera analysis "
                "(pull an Ollama vision model such as 'qwen2.5vl:3b' or set NIRA_VISION_MODEL)."
            )
            return cap

        vis = connector.analyze_image(
            cap.png_bytes,
            question=question,
            source=f"camera:{cap.device_name or device_index}",
            model=model,
        )
        if vis.success:
            cap.analysis = vis.analysis
            cap.used_vlm = True
            cap.vision_model = vis.model_name
            return cap

        cap.success = False
        cap.error = vis.error
        return cap

    def _maybe_save(self, png_bytes: bytes, save_to_disk: bool) -> str:
        if not save_to_disk or not png_bytes:
            return ""
        self.save_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        out = self.save_dir / f"cam_{ts}.png"
        out.write_bytes(png_bytes)
        return str(out)

