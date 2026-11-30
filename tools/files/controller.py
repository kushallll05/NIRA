"""File and document controller for NIRA."""

from __future__ import annotations

import csv
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
import xml.etree.ElementTree as ET
import zipfile

from tools.result import ToolResult


class FileController:
    """Manages secure file system operations and document reading."""

    PROTECTED_DIRECTORIES = {
        r"C:\Windows",
        r"C:\Program Files",
        r"C:\Program Files (x86)",
    }

    def __init__(self, base_directory: str | None = None) -> None:
        self.base_directory = Path(base_directory).resolve() if base_directory else Path.cwd()

    def _resolve_path(self, path: str) -> Path:
        """Resolve a relative or absolute path safely."""
        p = Path(path)
        if not p.is_absolute():
            p = (self.base_directory / p).resolve()
        else:
            p = p.resolve()
        return p

    def _is_protected(self, path: Path) -> bool:
        """Check if path falls within critical Windows system directories."""
        str_path = str(path).lower()
        for protected in self.PROTECTED_DIRECTORIES:
            if str_path.startswith(protected.lower()):
                return True
        return False

    def _is_vault_protected(self, path: Path) -> bool:
        """Check if path falls within NIRA Secure Vault storage."""
        try:
            vault_dir = (self.base_directory / "data" / "vault").resolve()
            resolved = path.resolve()
            return resolved == vault_dir or vault_dir in resolved.parents
        except Exception:
            return False

    def _is_secret_file(self, path: Path) -> bool:
        """Block direct reads of local credential files such as .env."""
        name = path.name.lower()
        if name in {".env.example", ".env.template", ".env.sample"}:
            return False
        return name == ".env" or name.startswith(".env.")

    # -------------------------------------------------------------------------
    # Core File Operations
    # -------------------------------------------------------------------------

    def read_text(self, path: str, max_bytes: int = 1_000_000) -> ToolResult:
        """Read text from a file up to max_bytes."""
        resolved = self._resolve_path(path)

        if self._is_vault_protected(resolved):
            return ToolResult(
                success=False,
                tool_name="file.read_text",
                error="Access denied: Secure Vault storage is protected from standard file operations.",
            )

        if self._is_secret_file(resolved):
            return ToolResult(
                success=False,
                tool_name="file.read_text",
                error="Access denied: Environment secret files cannot be read via file tools.",
            )

        if self._is_protected(resolved):
            return ToolResult(
                success=False,
                tool_name="file.read_text",
                error="Access denied: System-protected directory cannot be read via file tools.",
            )

        if not resolved.exists():
            return ToolResult(
                success=False,
                tool_name="file.read_text",
                error=f"File not found: '{path}'",
            )

        if not resolved.is_file():
            return ToolResult(
                success=False,
                tool_name="file.read_text",
                error=f"Path is not a regular file: '{path}'",
            )

        try:
            size = resolved.stat().st_size
            read_limit = min(size, max_bytes)

            with open(resolved, "r", encoding="utf-8", errors="replace") as f:
                content = f.read(read_limit)

            truncated = size > max_bytes

            return ToolResult(
                success=True,
                tool_name="file.read_text",
                message=f"Read {len(content)} characters from '{resolved.name}'.",
                data={
                    "path": str(resolved),
                    "filename": resolved.name,
                    "content": content,
                    "size_bytes": size,
                    "truncated": truncated,
                },
                verified=True,
            )
        except Exception as error:
            return ToolResult(
                success=False,
                tool_name="file.read_text",
                error=f"Failed to read file '{path}': {error}",
            )

    def write_text(self, path: str, content: str, overwrite: bool = True) -> ToolResult:
        """Write text to a file, creating parent directories if needed."""
        resolved = self._resolve_path(path)

        if self._is_vault_protected(resolved):
            return ToolResult(
                success=False,
                tool_name="file.write_text",
                error=f"Access denied: Secure Vault storage is protected from standard file operations.",
            )

        if self._is_protected(resolved):
            return ToolResult(
                success=False,
                tool_name="file.write_text",
                error=f"Writing to protected system directory is forbidden: '{path}'",
            )

        if resolved.exists() and not overwrite:
            return ToolResult(
                success=False,
                tool_name="file.write_text",
                error=f"File already exists and overwrite is False: '{path}'",
            )

        try:
            resolved.parent.mkdir(parents=True, exist_ok=True)
            with open(resolved, "w", encoding="utf-8") as f:
                f.write(content)

            return ToolResult(
                success=True,
                tool_name="file.write_text",
                message=f"Successfully wrote {len(content)} characters to '{resolved.name}'.",
                data={
                    "path": str(resolved),
                    "filename": resolved.name,
                    "bytes_written": len(content.encode("utf-8")),
                },
                verified=True,
            )
        except Exception as error:
            return ToolResult(
                success=False,
                tool_name="file.write_text",
                error=f"Failed to write file '{path}': {error}",
            )

    def append_text(self, path: str, content: str) -> ToolResult:
        """Append text to a file, creating parent directories if needed."""
        resolved = self._resolve_path(path)

        if self._is_vault_protected(resolved):
            return ToolResult(
                success=False,
                tool_name="file.append_text",
                error=f"Access denied: Secure Vault storage is protected from standard file operations.",
            )

        if self._is_protected(resolved):
            return ToolResult(
                success=False,
                tool_name="file.append_text",
                error=f"Writing to protected system directory is forbidden: '{path}'",
            )

        try:
            resolved.parent.mkdir(parents=True, exist_ok=True)
            with open(resolved, "a", encoding="utf-8") as f:
                f.write(content)

            return ToolResult(
                success=True,
                tool_name="file.append_text",
                message=f"Appended {len(content)} characters to '{resolved.name}'.",
                data={
                    "path": str(resolved),
                    "filename": resolved.name,
                    "bytes_appended": len(content.encode("utf-8")),
                },
                verified=True,
            )
        except Exception as error:
            return ToolResult(
                success=False,
                tool_name="file.append_text",
                error=f"Failed to append to file '{path}': {error}",
            )

    def list_directory(
        self,
        path: str = ".",
        recursive: bool = False,
        max_items: int = 200,
    ) -> ToolResult:
        """List files and folders in a directory."""
        resolved = self._resolve_path(path)

        if self._is_vault_protected(resolved):
            return ToolResult(
                success=False,
                tool_name="file.list_directory",
                error=f"Access denied: Secure Vault storage is protected from standard file operations.",
            )

        if not resolved.exists():
            return ToolResult(
                success=False,
                tool_name="file.list_directory",
                error=f"Directory not found: '{path}'",
            )

        if not resolved.is_dir():
            return ToolResult(
                success=False,
                tool_name="file.list_directory",
                error=f"Path is not a directory: '{path}'",
            )

        try:
            items: list[dict[str, Any]] = []

            iterator = resolved.rglob("*") if recursive else resolved.iterdir()
            for entry in iterator:
                if self._is_vault_protected(entry):
                    continue
                if len(items) >= max_items:
                    break
                try:
                    stat = entry.stat()
                    items.append({
                        "name": entry.name,
                        "path": str(entry),
                        "is_dir": entry.is_dir(),
                        "size_bytes": stat.st_size if entry.is_file() else 0,
                        "modified": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
                    })
                except Exception:
                    continue

            return ToolResult(
                success=True,
                tool_name="file.list_directory",
                message=f"Found {len(items)} items in '{resolved.name or str(resolved)}'.",
                data={
                    "directory": str(resolved),
                    "count": len(items),
                    "items": items,
                },
                verified=True,
            )
        except Exception as error:
            return ToolResult(
                success=False,
                tool_name="file.list_directory",
                error=f"Failed to list directory '{path}': {error}",
            )

    def file_info(self, path: str) -> ToolResult:
        """Get file or directory metadata."""
        resolved = self._resolve_path(path)

        if self._is_vault_protected(resolved):
            return ToolResult(
                success=False,
                tool_name="file.file_info",
                error=f"Access denied: Secure Vault storage is protected from standard file operations.",
            )

        if not resolved.exists():
            return ToolResult(
                success=False,
                tool_name="file.file_info",
                error=f"Path not found: '{path}'",
            )

        try:
            stat = resolved.stat()
            return ToolResult(
                success=True,
                tool_name="file.file_info",
                message=f"Retrieved information for '{resolved.name}'.",
                data={
                    "name": resolved.name,
                    "path": str(resolved),
                    "is_file": resolved.is_file(),
                    "is_dir": resolved.is_dir(),
                    "extension": resolved.suffix.lower(),
                    "size_bytes": stat.st_size,
                    "created": datetime.fromtimestamp(stat.st_ctime, tz=timezone.utc).isoformat(),
                    "modified": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
                },
                verified=True,
            )
        except Exception as error:
            return ToolResult(
                success=False,
                tool_name="file.file_info",
                error=f"Failed to get file info for '{path}': {error}",
            )

    def delete_file(self, path: str) -> ToolResult:
        """Delete a file safely."""
        resolved = self._resolve_path(path)

        if self._is_vault_protected(resolved):
            return ToolResult(
                success=False,
                tool_name="file.delete_file",
                error=f"Access denied: Secure Vault storage is protected from standard file operations.",
            )

        if not resolved.exists():
            return ToolResult(
                success=False,
                tool_name="file.delete_file",
                error=f"File not found: '{path}'",
            )

        if self._is_protected(resolved):
            return ToolResult(
                success=False,
                tool_name="file.delete_file",
                error=f"Deleting protected system files is forbidden: '{path}'",
            )

        if resolved.is_dir():
            return ToolResult(
                success=False,
                tool_name="file.delete_file",
                error=f"Path is a directory, not a file. Use directory management to delete directories: '{path}'",
            )

        try:
            resolved.unlink()
            return ToolResult(
                success=True,
                tool_name="file.delete_file",
                message=f"Deleted file '{resolved.name}'.",
                data={"path": str(resolved)},
                verified=True,
            )
        except Exception as error:
            return ToolResult(
                success=False,
                tool_name="file.delete_file",
                error=f"Failed to delete file '{path}': {error}",
            )

    # -------------------------------------------------------------------------
    # Document Reader (Word, Excel, PDF, Text)
    # -------------------------------------------------------------------------

    def read_document(self, path: str, max_chars: int = 50_000) -> ToolResult:
        """Read and extract text from documents (Word, Excel, Text, PDF)."""
        resolved = self._resolve_path(path)

        if self._is_vault_protected(resolved):
            return ToolResult(
                success=False,
                tool_name="file.read_document",
                error=f"Access denied: Secure Vault storage is protected from standard file operations.",
            )

        if not resolved.exists():
            return ToolResult(
                success=False,
                tool_name="file.read_document",
                error=f"Document not found: '{path}'",
            )

        suffix = resolved.suffix.lower()

        try:
            if suffix in (".docx", ".doc"):
                text = self._read_docx(resolved)
                doc_type = "Word Document"
            elif suffix in (".xlsx", ".xlsm", ".xls"):
                text = self._read_xlsx(resolved)
                doc_type = "Excel Spreadsheet"
            elif suffix == ".pdf":
                text = self._read_pdf(resolved)
                doc_type = "PDF Document"
            elif suffix == ".csv":
                text = self._read_csv(resolved)
                doc_type = "CSV Spreadsheet"
            else:
                # Fallback to plain text
                with open(resolved, "r", encoding="utf-8", errors="replace") as f:
                    text = f.read(max_chars * 2)
                doc_type = "Text File"

            truncated = len(text) > max_chars
            final_text = text[:max_chars]

            return ToolResult(
                success=True,
                tool_name="file.read_document",
                message=f"Extracted {len(final_text)} characters from {doc_type} '{resolved.name}'.",
                data={
                    "path": str(resolved),
                    "filename": resolved.name,
                    "doc_type": doc_type,
                    "content": final_text,
                    "total_chars": len(text),
                    "truncated": truncated,
                },
                verified=True,
            )
        except Exception as error:
            return ToolResult(
                success=False,
                tool_name="file.read_document",
                error=f"Failed to read document '{path}': {error}",
            )

    def _read_docx(self, path: Path) -> str:
        """Extract text from Word .docx file using OpenXML or python-docx."""
        # Try python-docx if installed
        try:
            import docx
            doc = docx.Document(str(path))
            return "\n".join(p.text for p in doc.paragraphs if p.text.strip())
        except ImportError:
            pass

        # Native OpenXML zip extraction
        with zipfile.ZipFile(path, "r") as z:
            xml_data = z.read("word/document.xml")
            tree = ET.fromstring(xml_data)
            ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
            paragraphs: list[str] = []
            for p in tree.iter(f"{ns}p"):
                texts = [t.text for t in p.iter(f"{ns}t") if t.text]
                line = "".join(texts).strip()
                if line:
                    paragraphs.append(line)
            return "\n".join(paragraphs)

    def _read_xlsx(self, path: Path) -> str:
        """Extract text/tables from Excel .xlsx file."""
        # Try openpyxl if installed
        try:
            import openpyxl
            wb = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
            lines: list[str] = []
            for sheetname in wb.sheetnames:
                lines.append(f"--- Sheet: {sheetname} ---")
                ws = wb[sheetname]
                for row in ws.iter_rows(values_only=True):
                    row_strs = [str(c) if c is not None else "" for c in row]
                    if any(row_strs):
                        lines.append("\t".join(row_strs))
            wb.close()
            return "\n".join(lines)
        except ImportError:
            pass

        # Native OpenXML zip extraction
        with zipfile.ZipFile(path, "r") as z:
            # Read shared strings if present
            shared_strings: list[str] = []
            if "xl/sharedStrings.xml" in z.namelist():
                tree = ET.fromstring(z.read("xl/sharedStrings.xml"))
                ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
                for si in tree.iter(f"{ns}si"):
                    t_nodes = [t.text for t in si.iter(f"{ns}t") if t.text]
                    shared_strings.append("".join(t_nodes))

            # Read first worksheet
            lines = []
            for sheet_name in [n for n in z.namelist() if n.startswith("xl/worksheets/sheet") and n.endswith(".xml")]:
                lines.append(f"--- {Path(sheet_name).stem.capitalize()} ---")
                sheet_tree = ET.fromstring(z.read(sheet_name))
                ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
                for row in sheet_tree.iter(f"{ns}row"):
                    row_vals = []
                    for c in row.iter(f"{ns}c"):
                        cell_type = c.get("t")
                        v = c.find(f"{ns}v")
                        if v is not None and v.text:
                            if cell_type == "s" and v.text.isdigit():
                                idx = int(v.text)
                                val = shared_strings[idx] if idx < len(shared_strings) else v.text
                            else:
                                val = v.text
                            row_vals.append(val)
                    if row_vals:
                        lines.append("\t".join(row_vals))

            return "\n".join(lines)

    def _read_csv(self, path: Path) -> str:
        """Extract text from CSV file."""
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            reader = csv.reader(f)
            lines = ["\t".join(row) for row in reader if row]
        return "\n".join(lines)

    def _read_pdf(self, path: Path) -> str:
        """Extract text from PDF file using PyMuPDF, pypdf, or pypdf2."""
        try:
            import fitz  # PyMuPDF
            doc = fitz.open(str(path))
            pages = [page.get_text() for page in doc]
            doc.close()
            return "\n".join(pages)
        except ImportError:
            pass

        try:
            import pypdf
            reader = pypdf.PdfReader(str(path))
            pages = [p.extract_text() or "" for p in reader.pages]
            return "\n".join(pages)
        except ImportError:
            pass

        return (
            f"[PDF Document: '{path.name}', size: {path.stat().st_size} bytes. "
            "Install PyMuPDF ('pip install pymupdf') for complete text extraction.]"
        )

