"""File system and document tools for NIRA."""

from __future__ import annotations

from typing import Any

from tools.base import Tool
from tools.files.controller import FileController
from tools.result import ToolResult


class FileReadTextTool(Tool):
    name = "file.read_text"
    description = "Read plain text or code from a file."
    risk_level = "safe"

    argument_schema = {
        "path": "string",
    }
    optional_arguments = {
        "max_bytes",
    }

    def __init__(self, controller: FileController) -> None:
        self.controller = controller

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        path = str(arguments.get("path") or "").strip()
        if not path:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="File path is required.",
            )

        max_bytes = int(arguments.get("max_bytes", 1_000_000))
        return self.controller.read_text(path, max_bytes=max_bytes)


class FileWriteTextTool(Tool):
    name = "file.write_text"
    description = "Write content to a file, creating parent folders if necessary."
    risk_level = "controlled"

    argument_schema = {
        "path": "string",
        "content": "string",
    }
    optional_arguments = {
        "overwrite",
    }

    def __init__(self, controller: FileController) -> None:
        self.controller = controller

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        path = str(arguments.get("path") or "").strip()
        if not path:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="File path is required.",
            )

        content = str(arguments.get("content", ""))
        overwrite = bool(arguments.get("overwrite", True))

        return self.controller.write_text(path, content=content, overwrite=overwrite)


class FileAppendTextTool(Tool):
    name = "file.append_text"
    description = "Append text content to the end of a file."
    risk_level = "controlled"

    argument_schema = {
        "path": "string",
        "content": "string",
    }

    def __init__(self, controller: FileController) -> None:
        self.controller = controller

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        path = str(arguments.get("path") or "").strip()
        if not path:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="File path is required.",
            )

        content = str(arguments.get("content", ""))
        return self.controller.append_text(path, content=content)


class FileListDirectoryTool(Tool):
    name = "file.list_directory"
    description = "List files and folders inside a directory."
    risk_level = "safe"

    argument_schema = {}
    optional_arguments = {
        "path",
        "recursive",
        "max_items",
    }

    def __init__(self, controller: FileController) -> None:
        self.controller = controller

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        path = str(arguments.get("path") or ".").strip()
        recursive = bool(arguments.get("recursive", False))
        max_items = int(arguments.get("max_items", 200))

        return self.controller.list_directory(
            path=path,
            recursive=recursive,
            max_items=max_items,
        )


class FileInfoTool(Tool):
    name = "file.file_info"
    description = "Get metadata about a file or folder (size, dates, type)."
    risk_level = "safe"

    argument_schema = {
        "path": "string",
    }

    def __init__(self, controller: FileController) -> None:
        self.controller = controller

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        path = str(arguments.get("path") or "").strip()
        if not path:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="Path is required.",
            )
        return self.controller.file_info(path)


class FileDeleteTool(Tool):
    name = "file.delete_file"
    description = "Delete a file from the filesystem."
    risk_level = "sensitive"

    argument_schema = {
        "path": "string",
    }

    def __init__(self, controller: FileController) -> None:
        self.controller = controller

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        path = str(arguments.get("path") or "").strip()
        if not path:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="File path is required.",
            )
        return self.controller.delete_file(path)


class FileReadDocumentTool(Tool):
    name = "file.read_document"
    description = "Read and extract text from a document (Word .docx, Excel .xlsx, PDF, CSV, Text)."
    risk_level = "safe"

    argument_schema = {
        "path": "string",
    }
    optional_arguments = {
        "max_chars",
    }

    def __init__(self, controller: FileController) -> None:
        self.controller = controller

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        path = str(arguments.get("path") or "").strip()
        if not path:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="Document path is required.",
            )

        max_chars = int(arguments.get("max_chars", 50_000))
        return self.controller.read_document(path, max_chars=max_chars)

