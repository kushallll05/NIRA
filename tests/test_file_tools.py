"""Unit tests for NIRA file and document tools."""

import io
from pathlib import Path
import tempfile
import xml.etree.ElementTree as ET
import zipfile

import pytest

from autonomy.action_resolver import ActionResolver
from autonomy.planning import PlanStep, PlanningEngine
from autonomy.goals import Goal
from cognition.tool_selector import ToolSelector
from tools.files.controller import FileController
from tools.files.file_tools import (
    FileAppendTextTool,
    FileDeleteTool,
    FileInfoTool,
    FileListDirectoryTool,
    FileReadDocumentTool,
    FileReadTextTool,
    FileWriteTextTool,
)
from tools.registry import ToolRegistry


@pytest.fixture
def temp_dir():
    with tempfile.TemporaryDirectory() as td:
        yield Path(td)


@pytest.fixture
def file_controller(temp_dir):
    return FileController(base_directory=str(temp_dir))


@pytest.fixture
def file_registry(file_controller):
    reg = ToolRegistry()
    reg.register(FileReadTextTool(file_controller))
    reg.register(FileWriteTextTool(file_controller))
    reg.register(FileAppendTextTool(file_controller))
    reg.register(FileListDirectoryTool(file_controller))
    reg.register(FileInfoTool(file_controller))
    reg.register(FileDeleteTool(file_controller))
    reg.register(FileReadDocumentTool(file_controller))
    return reg


def test_write_and_read_text(file_controller, temp_dir):
    rel_path = "subfolder/hello.txt"
    write_res = file_controller.write_text(rel_path, "Hello, NIRA!")
    assert write_res.success is True
    assert (temp_dir / rel_path).exists()

    read_res = file_controller.read_text(rel_path)
    assert read_res.success is True
    assert read_res.data["content"] == "Hello, NIRA!"


def test_append_text(file_controller, temp_dir):
    rel_path = "log.txt"
    file_controller.write_text(rel_path, "Line 1\n")
    append_res = file_controller.append_text(rel_path, "Line 2\n")
    assert append_res.success is True

    read_res = file_controller.read_text(rel_path)
    assert read_res.data["content"] == "Line 1\nLine 2\n"


def test_list_directory(file_controller, temp_dir):
    file_controller.write_text("file1.txt", "one")
    file_controller.write_text("file2.txt", "two")
    file_controller.write_text("dir1/file3.txt", "three")

    res = file_controller.list_directory(".")
    assert res.success is True
    names = [item["name"] for item in res.data["items"]]
    assert "file1.txt" in names
    assert "file2.txt" in names
    assert "dir1" in names


def test_file_info(file_controller, temp_dir):
    file_controller.write_text("sample.py", "print('hi')")
    res = file_controller.file_info("sample.py")
    assert res.success is True
    assert res.data["is_file"] is True
    assert res.data["extension"] == ".py"
    assert res.data["size_bytes"] > 0


def test_delete_file(file_controller, temp_dir):
    file_controller.write_text("to_delete.txt", "bye")
    target = temp_dir / "to_delete.txt"
    assert target.exists()

    res = file_controller.delete_file("to_delete.txt")
    assert res.success is True
    assert not target.exists()


def test_protected_directory_safety(file_controller):
    res = file_controller.write_text(r"C:\Windows\System32\evil.txt", "bad")
    assert res.success is False
    assert "forbidden" in res.error.lower()


def test_read_docx_document(file_controller, temp_dir):
    # Construct a valid minimal .docx file with OpenXML in memory
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
        xml_str = (
            f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<w:document xmlns:w="{ns}">'
            f'<w:body>'
            f'<w:p><w:r><w:t>Hello from Word Document!</w:t></w:r></w:p>'
            f'<w:p><w:r><w:t>Second paragraph here.</w:t></w:r></w:p>'
            f'</w:body></w:document>'
        )
        z.writestr("word/document.xml", xml_str)

    docx_path = temp_dir / "report.docx"
    with open(docx_path, "wb") as f:
        f.write(buf.getvalue())

    res = file_controller.read_document("report.docx")
    assert res.success is True
    assert "Word Document" in res.data["doc_type"]
    assert "Hello from Word Document!" in res.data["content"]
    assert "Second paragraph here." in res.data["content"]


def test_read_xlsx_document(file_controller, temp_dir):
    # Construct a minimal .xlsx file with OpenXML in memory
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
        xml_sheet = (
            f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<worksheet xmlns="{ns}"><sheetData>'
            f'<row r="1"><c r="A1"><v>100</v></c><c r="B1"><v>200</v></c></row>'
            f'</sheetData></worksheet>'
        )
        z.writestr("xl/worksheets/sheet1.xml", xml_sheet)

    xlsx_path = temp_dir / "data.xlsx"
    with open(xlsx_path, "wb") as f:
        f.write(buf.getvalue())

    res = file_controller.read_document("data.xlsx")
    assert res.success is True
    assert "Excel Spreadsheet" in res.data["doc_type"]
    assert "100" in res.data["content"]
    assert "200" in res.data["content"]


def test_read_csv_document(file_controller, temp_dir):
    csv_content = "Name,Age,Role\nAlice,30,Engineer\nBob,25,Designer\n"
    file_controller.write_text("users.csv", csv_content)

    res = file_controller.read_document("users.csv")
    assert res.success is True
    assert "CSV Spreadsheet" in res.data["doc_type"]
    assert "Alice" in res.data["content"]
    assert "Engineer" in res.data["content"]


def test_file_tools_execution(file_registry):
    write_tool = file_registry.get("file.write_text")
    res_w = write_tool.execute({"path": "test.txt", "content": "tool test"})
    assert res_w.success is True

    read_tool = file_registry.get("file.read_text")
    res_r = read_tool.execute({"path": "test.txt"})
    assert res_r.success is True
    assert res_r.data["content"] == "tool test"


def test_action_resolver_file_commands(file_registry):
    resolver = ActionResolver(registry=file_registry)

    # List files
    res = resolver.resolve(PlanStep(description="list files"))
    assert res.success is True
    assert res.action.tool_name == "file.list_directory"

    # Read text file
    res = resolver.resolve(PlanStep(description="read file notes.txt"))
    assert res.success is True
    assert res.action.tool_name == "file.read_text"
    assert res.action.arguments["path"] == "notes.txt"

    # Read docx document
    res = resolver.resolve(PlanStep(description="read document report.docx"))
    assert res.success is True
    assert res.action.tool_name == "file.read_document"
    assert res.action.arguments["path"] == "report.docx"

    # File info
    res = resolver.resolve(PlanStep(description="file info config.json"))
    assert res.success is True
    assert res.action.tool_name == "file.file_info"

    # Delete file
    res = resolver.resolve(PlanStep(description="delete file temp.txt"))
    assert res.success is True
    assert res.action.tool_name == "file.delete_file"


def test_tool_selector_file_commands(file_registry):
    selector = ToolSelector(model=None, registry=file_registry)

    sel = selector.select("list directory")
    assert sel.success is True
    assert sel.action.tool_name == "file.list_directory"

    sel = selector.select("read file script.py")
    assert sel.success is True
    assert sel.action.tool_name == "file.read_text"


def test_planning_engine_file_goal():
    engine = PlanningEngine(model=None)
    goal = Goal(title="List files")
    plan = engine.create_plan(goal)
    assert len(plan.steps) == 1
    assert "list files" in plan.steps[0].description.lower()

