from __future__ import annotations

import asyncio
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from server.mcp_hub_auth import McpHubAuthorizationError


class TestPptxToolAuthEnforcement(unittest.TestCase):
    """Auth enforcement tests for all 7 PowerPoint tools."""

    def _make_mock_ctx(self) -> MagicMock:
        ctx = MagicMock()
        ctx.request_context = None
        return ctx

    def test_pptx_create_project_auth_denied(self) -> None:
        from server.main import pptx_create_project
        result = asyncio.run(
            pptx_create_project(
                params=MagicMock(project_name="test", output_dir=None, slide_format="16x9"),
                ctx=self._make_mock_ctx(),
            )
        )
        parsed = json.loads(result)
        self.assertEqual(parsed["error"], "Authorization denied")

    def test_pptx_import_sources_auth_denied(self) -> None:
        from server.main import pptx_import_sources
        result = asyncio.run(
            pptx_import_sources(
                params=MagicMock(project_name="test", sources=["/tmp/x.txt"], output_dir=None),
                ctx=self._make_mock_ctx(),
            )
        )
        parsed = json.loads(result)
        self.assertEqual(parsed["error"], "Authorization denied")

    def test_pptx_read_file_auth_denied(self) -> None:
        from server.main import pptx_read_file
        result = asyncio.run(
            pptx_read_file(
                params=MagicMock(project_name="test", file_path="test.txt", output_dir=None),
                ctx=self._make_mock_ctx(),
            )
        )
        parsed = json.loads(result)
        self.assertEqual(parsed["error"], "Authorization denied")

    def test_pptx_save_design_spec_auth_denied(self) -> None:
        from server.main import pptx_save_design_spec
        result = asyncio.run(
            pptx_save_design_spec(
                params=MagicMock(project_name="test", content="# spec", format="markdown", output_dir=None),
                ctx=self._make_mock_ctx(),
            )
        )
        parsed = json.loads(result)
        self.assertEqual(parsed["error"], "Authorization denied")

    def test_pptx_save_speaker_notes_auth_denied(self) -> None:
        from server.main import pptx_save_speaker_notes
        result = asyncio.run(
            pptx_save_speaker_notes(
                params=MagicMock(project_name="test", content="## Slide 1\nNotes", output_dir=None),
                ctx=self._make_mock_ctx(),
            )
        )
        parsed = json.loads(result)
        self.assertEqual(parsed["error"], "Authorization denied")

    def test_pptx_save_svg_slides_auth_denied(self) -> None:
        from server.main import pptx_save_svg_slides
        result = asyncio.run(
            pptx_save_svg_slides(
                params=MagicMock(
                    project_name="test",
                    slides=[MagicMock(slide_number=1, svg_content="<svg></svg>")],
                    output_dir=None,
                ),
                ctx=self._make_mock_ctx(),
            )
        )
        parsed = json.loads(result)
        self.assertEqual(parsed["error"], "Authorization denied")

    def test_pptx_compile_auth_denied(self) -> None:
        from server.main import pptx_compile
        result = asyncio.run(
            pptx_compile(
                params=MagicMock(project_name="test", output_dir=None, output_filename=None),
                ctx=self._make_mock_ctx(),
            )
        )
        parsed = json.loads(result)
        self.assertEqual(parsed["error"], "Authorization denied")


class TestPptxToolInputValidation(unittest.TestCase):
    """Pydantic input validation for PowerPoint tools."""

    def test_create_project_requires_name(self) -> None:
        from server.main import PptxCreateProjectInput
        with self.assertRaises(Exception):
            PptxCreateProjectInput()  # type: ignore

    def test_create_project_default_format(self) -> None:
        from server.main import PptxCreateProjectInput
        params = PptxCreateProjectInput(project_name="test")
        self.assertEqual(params.slide_format, "16x9")
        self.assertIsNone(params.output_dir)

    def test_import_sources_requires_sources(self) -> None:
        from server.main import PptxImportSourcesInput
        with self.assertRaises(Exception):
            PptxImportSourcesInput()  # type: ignore

    def test_import_sources_requires_non_empty_sources(self) -> None:
        from server.main import PptxImportSourcesInput
        with self.assertRaises(Exception):
            PptxImportSourcesInput(project_name="test", sources=[])

    def test_read_file_requires_file_path(self) -> None:
        from server.main import PptxReadFileInput
        with self.assertRaises(Exception):
            PptxReadFileInput()  # type: ignore

    def test_save_design_spec_requires_content(self) -> None:
        from server.main import PptxSaveDesignSpecInput
        with self.assertRaises(Exception):
            PptxSaveDesignSpecInput()  # type: ignore

    def test_save_design_spec_default_format(self) -> None:
        from server.main import PptxSaveDesignSpecInput
        params = PptxSaveDesignSpecInput(project_name="test", content="# spec")
        self.assertEqual(params.format, "markdown")

    def test_save_speaker_notes_requires_content(self) -> None:
        from server.main import PptxSaveSpeakerNotesInput
        with self.assertRaises(Exception):
            PptxSaveSpeakerNotesInput()  # type: ignore

    def test_save_svg_slides_requires_slides(self) -> None:
        from server.main import PptxSaveSvgSlidesInput
        with self.assertRaises(Exception):
            PptxSaveSvgSlidesInput()  # type: ignore

    def test_save_svg_slides_slide_number_min(self) -> None:
        from server.main import PptxSaveSvgSlidesInput, SvgSlideEntry
        with self.assertRaises(Exception):
            PptxSaveSvgSlidesInput(
                project_name="test",
                slides=[SvgSlideEntry(slide_number=0, svg_content="<svg></svg>")],
            )

    def test_compile_requires_project_name(self) -> None:
        from server.main import PptxCompileInput
        with self.assertRaises(Exception):
            PptxCompileInput()  # type: ignore


class TestPptxPathTraversalSecurity(unittest.TestCase):
    """Path traversal security tests for pptx_read_file."""

    def test_project_name_rejects_traversal(self) -> None:
        from server.main import _validate_project_name
        with self.assertRaises(ValueError):
            _validate_project_name("../etc")
        with self.assertRaises(ValueError):
            _validate_project_name("foo/../../bar")
        with self.assertRaises(ValueError):
            _validate_project_name("foo\\..\\bar")

    def test_read_file_blocks_path_traversal(self) -> None:
        from server.main import _pptx_read_file_impl, PptxReadFileInput
        from server.main import _find_project_dir

        with tempfile.TemporaryDirectory() as tmpdir:
            # Create a minimal project
            project_dir = Path(tmpdir) / "test_proj"
            project_dir.mkdir()
            (project_dir / "safe.txt").write_text("hello")

            # Try to read outside project
            params = PptxReadFileInput(
                project_name="test_proj",
                file_path="../safe.txt",
                output_dir=tmpdir,
            )
            result = _pptx_read_file_impl(params)
            parsed = json.loads(result)
            self.assertIn("error", parsed)
            self.assertIn("traversal", parsed["error"].lower())

    def test_read_file_blocks_absolute_path_escape(self) -> None:
        from server.main import _pptx_read_file_impl, PptxReadFileInput

        with tempfile.TemporaryDirectory() as tmpdir:
            project_dir = Path(tmpdir) / "test_proj"
            project_dir.mkdir()

            params = PptxReadFileInput(
                project_name="test_proj",
                file_path="/etc/passwd",
                output_dir=tmpdir,
            )
            result = _pptx_read_file_impl(params)
            parsed = json.loads(result)
            self.assertIn("error", parsed)

    def test_svg_validation_blocks_external_http(self) -> None:
        from server.main import _validate_svg_content
        with self.assertRaises(ValueError):
            _validate_svg_content("<svg><img src='http://evil.com/img.png'/></svg>")
        with self.assertRaises(ValueError):
            _validate_svg_content("<svg><object data='https://evil.com/x.swf'></object></svg>")

    def test_svg_validation_allows_local(self) -> None:
        from server.main import _validate_svg_content
        # Should not raise
        _validate_svg_content("<svg><rect x='0' y='0' width='100' height='100'/></svg>")


class TestPptxToolResponseFormat(unittest.TestCase):
    """Response format tests for PowerPoint tool _impl functions."""

    def test_create_project_returns_json(self) -> None:
        from server.main import _pptx_create_project_impl, PptxCreateProjectInput

        with tempfile.TemporaryDirectory() as tmpdir:
            result = _pptx_create_project_impl(
                PptxCreateProjectInput(project_name="test_ppt", output_dir=tmpdir)
            )
            parsed = json.loads(result)
            self.assertIn("status", parsed)
            self.assertEqual(parsed["status"], "created")
            self.assertIn("project_path", parsed)

    def test_create_project_returns_error_json_on_duplicate(self) -> None:
        from server.main import _pptx_create_project_impl, PptxCreateProjectInput

        with tempfile.TemporaryDirectory() as tmpdir:
            _pptx_create_project_impl(
                PptxCreateProjectInput(project_name="dup_test", output_dir=tmpdir)
            )
            result = _pptx_create_project_impl(
                PptxCreateProjectInput(project_name="dup_test", output_dir=tmpdir)
            )
            parsed = json.loads(result)
            self.assertIn("error", parsed)

    def test_read_file_returns_project_not_found(self) -> None:
        from server.main import _pptx_read_file_impl, PptxReadFileInput

        result = _pptx_read_file_impl(
            PptxReadFileInput(project_name="nonexistent", file_path="test.txt", output_dir="/tmp")
        )
        parsed = json.loads(result)
        self.assertIn("error", parsed)
        self.assertIn("not found", parsed["error"].lower())

    def test_save_design_spec_returns_saved(self) -> None:
        from server.main import _pptx_save_design_spec_impl, PptxSaveDesignSpecInput
        from server.main import _pptx_create_project_impl, PptxCreateProjectInput

        with tempfile.TemporaryDirectory() as tmpdir:
            _pptx_create_project_impl(
                PptxCreateProjectInput(project_name="spec_test", output_dir=tmpdir)
            )
            result = _pptx_save_design_spec_impl(
                PptxSaveDesignSpecInput(
                    project_name="spec_test",
                    content="# Test Spec\n\nSome content here",
                    format="markdown",
                    output_dir=tmpdir,
                )
            )
            parsed = json.loads(result)
            self.assertEqual(parsed["status"], "saved")
            self.assertIn("file", parsed)
            self.assertIn("size_bytes", parsed)

    def test_save_speaker_notes_returns_saved(self) -> None:
        from server.main import _pptx_save_speaker_notes_impl, PptxSaveSpeakerNotesInput
        from server.main import _pptx_create_project_impl, PptxCreateProjectInput

        with tempfile.TemporaryDirectory() as tmpdir:
            _pptx_create_project_impl(
                PptxCreateProjectInput(project_name="notes_test", output_dir=tmpdir)
            )
            result = _pptx_save_speaker_notes_impl(
                PptxSaveSpeakerNotesInput(
                    project_name="notes_test",
                    content="## Slide 1\nWelcome to the presentation.",
                    output_dir=tmpdir,
                )
            )
            parsed = json.loads(result)
            self.assertEqual(parsed["status"], "saved")
            self.assertIn("file", parsed)

    def test_save_svg_slides_returns_saved(self) -> None:
        from server.main import _pptx_save_svg_slides_impl, PptxSaveSvgSlidesInput, SvgSlideEntry
        from server.main import _pptx_create_project_impl, PptxCreateProjectInput

        with tempfile.TemporaryDirectory() as tmpdir:
            _pptx_create_project_impl(
                PptxCreateProjectInput(project_name="svg_test", output_dir=tmpdir)
            )
            result = _pptx_save_svg_slides_impl(
                PptxSaveSvgSlidesInput(
                    project_name="svg_test",
                    slides=[
                        SvgSlideEntry(
                            slide_number=1,
                            svg_content="<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 1920 1080'><rect width='1920' height='1080' fill='white'/></svg>",
                        ),
                        SvgSlideEntry(
                            slide_number=2,
                            svg_content="<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 1920 1080'><text x='100' y='100'>Slide 2</text></svg>",
                        ),
                    ],
                    output_dir=tmpdir,
                )
            )
            parsed = json.loads(result)
            self.assertEqual(parsed["status"], "saved")
            self.assertEqual(parsed["saved_count"], 2)
            self.assertIn("slide_01_content.svg", parsed["saved"])
            self.assertIn("slide_02_content.svg", parsed["saved"])

    def test_save_svg_slides_blocks_external_http(self) -> None:
        from server.main import _pptx_save_svg_slides_impl, PptxSaveSvgSlidesInput, SvgSlideEntry
        from server.main import _pptx_create_project_impl, PptxCreateProjectInput

        with tempfile.TemporaryDirectory() as tmpdir:
            _pptx_create_project_impl(
                PptxCreateProjectInput(project_name="svg_sec_test", output_dir=tmpdir)
            )
            result = _pptx_save_svg_slides_impl(
                PptxSaveSvgSlidesInput(
                    project_name="svg_sec_test",
                    slides=[
                        SvgSlideEntry(
                            slide_number=1,
                            svg_content="<svg><img src='http://evil.com/hack.png'/></svg>",
                        ),
                    ],
                    output_dir=tmpdir,
                )
            )
            parsed = json.loads(result)
            self.assertEqual(parsed["saved_count"], 0)
            self.assertEqual(len(parsed["errors"]), 1)
            self.assertIn("blocked", parsed["errors"][0].lower())

    def test_compile_returns_error_no_project(self) -> None:
        from server.main import _pptx_compile_impl, PptxCompileInput

        result = _pptx_compile_impl(
            PptxCompileInput(project_name="nonexistent", output_dir="/tmp")
        )
        parsed = json.loads(result)
        self.assertIn("error", parsed)

    def test_compile_returns_error_no_svg(self) -> None:
        from server.main import _pptx_compile_impl, PptxCompileInput
        from server.main import _pptx_create_project_impl, PptxCreateProjectInput

        with tempfile.TemporaryDirectory() as tmpdir:
            _pptx_create_project_impl(
                PptxCreateProjectInput(project_name="empty_compile", output_dir=tmpdir)
            )
            result = _pptx_compile_impl(
                PptxCompileInput(project_name="empty_compile", output_dir=tmpdir)
            )
            parsed = json.loads(result)
            self.assertIn("error", parsed)
            self.assertIn("svg", parsed["error"].lower())

    def test_import_sources_returns_error_no_project(self) -> None:
        from server.main import _pptx_import_sources_impl, PptxImportSourcesInput

        result = _pptx_import_sources_impl(
            PptxImportSourcesInput(
                project_name="nonexistent",
                sources=["/tmp/test.txt"],
                output_dir="/tmp",
            )
        )
        parsed = json.loads(result)
        self.assertIn("error", parsed)


class TestPptxHelperFunctions(unittest.TestCase):
    """Tests for helper functions used by PowerPoint tools."""

    def test_resolve_output_dir_default(self) -> None:
        from server.main import _resolve_output_dir
        result = _resolve_output_dir(None)
        self.assertEqual(result, "./pptx_projects")

    def test_resolve_output_dir_custom(self) -> None:
        from server.main import _resolve_output_dir
        result = _resolve_output_dir("/custom/path")
        self.assertEqual(result, "/custom/path")

    def test_find_project_dir_not_found(self) -> None:
        from server.main import _find_project_dir
        result = _find_project_dir("nonexistent", "/tmp")
        self.assertIsNone(result)

    def test_find_project_dir_found(self) -> None:
        from server.main import _find_project_dir
        with tempfile.TemporaryDirectory() as tmpdir:
            (Path(tmpdir) / "my_project").mkdir()
            result = _find_project_dir("my_project", tmpdir)
            self.assertIsNotNone(result)
            self.assertEqual(result.name, "my_project")

    def test_validate_project_name_clean(self) -> None:
        from server.main import _validate_project_name
        result = _validate_project_name("my_project")
        self.assertEqual(result, "my_project")

    def test_validate_project_name_rejects_traversal(self) -> None:
        from server.main import _validate_project_name
        with self.assertRaises(ValueError):
            _validate_project_name("../etc")


class TestPptxSlideFormatMapping(unittest.TestCase):
    """Tests for slide format mapping."""

    def test_format_map(self) -> None:
        from server.main import _SLIDE_FORMAT_MAP
        self.assertEqual(_SLIDE_FORMAT_MAP["16x9"], "ppt169")
        self.assertEqual(_SLIDE_FORMAT_MAP["4x3"], "ppt43")
        self.assertEqual(_SLIDE_FORMAT_MAP["1080p"], "ppt1080p")
        self.assertEqual(_SLIDE_FORMAT_MAP["a4"], "a4")
        self.assertEqual(_SLIDE_FORMAT_MAP["1080x1920"], "ppt1080x1920")


if __name__ == "__main__":
    unittest.main()
