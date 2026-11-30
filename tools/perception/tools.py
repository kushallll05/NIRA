"""Perception tools exposed to NIRA through ToolRegistry & ToolExecutor."""

from __future__ import annotations

from typing import Any

from perception.camera import CameraPerception
from perception.permissions import PerceptionModality, PerceptionPermissionGate
from perception.screen import ScreenPerception
from perception.vision import VisionConnector
from tools.base import Tool
from tools.result import ToolResult


class PerceptionStatusTool(Tool):
    name = "perception.status"
    description = "Check whether temporary screen or camera access is currently enabled."
    risk_level = "safe"
    argument_schema: dict[str, str] = {}

    def __init__(self, permission_gate: PerceptionPermissionGate) -> None:
        self.permission_gate = permission_gate

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        status = self.permission_gate.status()
        return ToolResult(
            success=True,
            tool_name=self.name,
            verified=True,
            data=status,
            message=(
                f"Screen: {'ON' if status['screen']['active'] else 'OFF'}, "
                f"Camera: {'ON' if status['camera']['active'] else 'OFF'}"
            ),
        )


class PerceptionGrantAccessTool(Tool):
    name = "perception.grant_access"
    description = "Grant temporary, auto-expiring permission for screen or camera perception."
    risk_level = "sensitive"
    argument_schema = {"modality": "string"}
    optional_arguments = {"duration_seconds", "reason"}

    def __init__(self, permission_gate: PerceptionPermissionGate) -> None:
        self.permission_gate = permission_gate

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        modality = arguments.get("modality", "")
        duration = arguments.get("duration_seconds")
        reason = str(arguments.get("reason", "Explicit user authorization"))
        try:
            grant_obj = self.permission_gate.grant(
                modality=modality,
                duration_seconds=float(duration) if duration is not None else None,
                reason=reason,
            )
            return ToolResult(
                success=True,
                tool_name=self.name,
                verified=True,
                data={
                    "modality": grant_obj.modality.value,
                    "duration_seconds": grant_obj.duration_seconds,
                    "active": True,
                },
                message=(
                    f"Temporary {grant_obj.modality.value} access enabled for "
                    f"{int(grant_obj.duration_seconds)}s."
                ),
            )
        except Exception as exc:
            return ToolResult(success=False, tool_name=self.name, error=str(exc))


class PerceptionRevokeAccessTool(Tool):
    name = "perception.revoke_access"
    description = "Immediately revoke screen, camera, or all perception permissions."
    risk_level = "safe"
    argument_schema = {"modality": "string"}

    def __init__(self, permission_gate: PerceptionPermissionGate) -> None:
        self.permission_gate = permission_gate

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        mod = str(arguments.get("modality", "all")).strip().lower()
        try:
            if mod == "all":
                self.permission_gate.revoke_all(reason="Explicit user revocation")
                return ToolResult(
                    success=True,
                    tool_name=self.name,
                    verified=True,
                    data=self.permission_gate.status(),
                    message="All perception access revoked.",
                )
            self.permission_gate.revoke(mod, reason="Explicit user revocation")
            return ToolResult(
                success=True,
                tool_name=self.name,
                verified=True,
                data=self.permission_gate.status(),
                message=f"Revoked {mod} perception access.",
            )
        except Exception as exc:
            return ToolResult(success=False, tool_name=self.name, error=str(exc))


class PerceptionCaptureScreenTool(Tool):
    name = "perception.capture_screen"
    description = "Capture current screen or active window (requires explicit temporary screen permission)."
    risk_level = "controlled"
    argument_schema: dict[str, str] = {}
    optional_arguments = {"active_window_only", "save_to_disk"}

    def __init__(self, screen: ScreenPerception) -> None:
        self.screen = screen

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        active_only = bool(arguments.get("active_window_only", False))
        save_to_disk = bool(arguments.get("save_to_disk", False))
        cap = self.screen.capture_screen(
            active_window_only=active_only,
            save_to_disk=save_to_disk,
        )
        if not cap.success:
            return ToolResult(success=False, tool_name=self.name, error=cap.error)
        return ToolResult(
            success=True,
            tool_name=self.name,
            verified=True,
            data={
                "width": cap.width,
                "height": cap.height,
                "bytes": len(cap.png_bytes),
                "saved_path": cap.saved_path,
                "window_title": cap.window_title,
                "timestamp": cap.timestamp,
            },
            message=f"Captured screen ({cap.width}x{cap.height}, window: '{cap.window_title}').",
        )


class PerceptionReadScreenTool(Tool):
    name = "perception.read_screen"
    description = (
        "Capture screen, extract visible OCR/UI text, and analyze visually via VLM/LLM "
        "under explicit screen permission."
    )
    risk_level = "controlled"
    argument_schema: dict[str, str] = {}
    optional_arguments = {"active_window_only", "question", "save_to_disk"}

    def __init__(
        self,
        screen: ScreenPerception,
        model: Any | None = None,
        vision_connector: VisionConnector | None = None,
    ) -> None:
        self.screen = screen
        self.model = model
        self.vision_connector = vision_connector

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        active_only = bool(arguments.get("active_window_only", False))
        question = str(arguments.get("question", "")).strip()
        save_to_disk = bool(arguments.get("save_to_disk", False))
        cap = self.screen.read_screen(
            active_window_only=active_only,
            question=question,
            model=self.model,
            vision_connector=self.vision_connector,
            save_to_disk=save_to_disk,
        )
        if not cap.success:
            return ToolResult(success=False, tool_name=self.name, error=cap.error)
        return ToolResult(
            success=True,
            tool_name=self.name,
            verified=True,
            data={
                "window_title": cap.window_title,
                "ocr_text": cap.ocr_text,
                "analysis": cap.analysis,
                "used_vlm": cap.used_vlm,
                "vision_model": cap.vision_model,
                "saved_path": cap.saved_path,
                "timestamp": cap.timestamp,
            },
            message=cap.analysis or cap.ocr_text or f"Screen read ({cap.window_title}).",
        )


class PerceptionAnalyzeCameraTool(Tool):
    name = "perception.analyze_camera"
    description = (
        "Capture a camera frame and analyze it visually using the multimodal VLM connector "
        "(requires explicit temporary camera permission)."
    )
    risk_level = "controlled"
    argument_schema: dict[str, str] = {}
    optional_arguments = {"question", "device_index", "save_to_disk"}

    def __init__(
        self,
        camera: CameraPerception,
        model: Any | None = None,
        vision_connector: VisionConnector | None = None,
    ) -> None:
        self.camera = camera
        self.model = model
        self.vision_connector = vision_connector

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        question = (
            str(arguments.get("question", "")).strip()
            or "Describe what you see in this camera image."
        )
        device_index = int(arguments.get("device_index", 0))
        save_to_disk = bool(arguments.get("save_to_disk", False))
        frame = self.camera.analyze_frame(
            question=question,
            device_index=device_index,
            save_to_disk=save_to_disk,
            model=self.model,
            vision_connector=self.vision_connector,
        )
        if not frame.success:
            return ToolResult(success=False, tool_name=self.name, error=frame.error)
        return ToolResult(
            success=True,
            tool_name=self.name,
            verified=True,
            data={
                "device_name": frame.device_name,
                "analysis": frame.analysis,
                "used_vlm": frame.used_vlm,
                "vision_model": frame.vision_model,
                "bytes": len(frame.png_bytes),
                "saved_path": frame.saved_path,
                "timestamp": frame.timestamp,
            },
            message=frame.analysis or f"Analyzed camera frame from {frame.device_name}.",
        )


class PerceptionCaptureCameraTool(Tool):
    name = "perception.capture_camera"
    description = "Capture a single camera snapshot (requires explicit temporary camera permission)."
    risk_level = "controlled"
    argument_schema: dict[str, str] = {}
    optional_arguments = {"device_index", "save_to_disk"}

    def __init__(self, camera: CameraPerception) -> None:
        self.camera = camera

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        device_index = int(arguments.get("device_index", 0))
        save_to_disk = bool(arguments.get("save_to_disk", False))
        frame = self.camera.capture_frame(
            device_index=device_index,
            save_to_disk=save_to_disk,
        )
        if not frame.success:
            return ToolResult(success=False, tool_name=self.name, error=frame.error)
        return ToolResult(
            success=True,
            tool_name=self.name,
            verified=True,
            data={
                "device_name": frame.device_name,
                "bytes": len(frame.png_bytes),
                "saved_path": frame.saved_path,
                "timestamp": frame.timestamp,
            },
            message=f"Captured camera frame from {frame.device_name}.",
        )

