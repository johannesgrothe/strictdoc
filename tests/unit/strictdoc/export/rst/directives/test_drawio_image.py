import os
import struct
import zlib

from py_drawio_tools.exporter import DrawIoExporter, ExportFailedError

from strictdoc.formats.rst.rst_to_html_fragment_writer import (
    RstToHtmlFragmentWriter,
)
from strictdoc.core.project_config import ProjectConfig

FIXTURES_PATH = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "fixtures")
)
RENDERED_PNG_PATH = os.path.join(
    FIXTURES_PATH, "_assets", "diagram__pagerino.png"
)


# DrawioImage reads the exported PNG's header to size the image, so the stubs
# have to write a real PNG, not arbitrary bytes.
FAKE_PNG_WIDTH = 200
FAKE_PNG_HEIGHT = 100


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data)
    return (
        struct.pack(">I", len(data))
        + chunk_type
        + data
        + struct.pack(">I", crc)
    )


def _write_fake_png(out_path) -> None:
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    # 8-bit grayscale, one filter byte plus one pixel byte per row.
    ihdr = struct.pack(
        ">IIBBBBB", FAKE_PNG_WIDTH, FAKE_PNG_HEIGHT, 8, 0, 0, 0, 0
    )
    pixels = b"".join(
        b"\x00" + b"\x00" * FAKE_PNG_WIDTH for _ in range(FAKE_PNG_HEIGHT)
    )
    with open(out_path, "wb") as file_:
        file_.write(b"\x89PNG\r\n\x1a\n")
        file_.write(_png_chunk(b"IHDR", ihdr))
        file_.write(_png_chunk(b"IDAT", zlib.compress(pixels)))
        file_.write(_png_chunk(b"IEND", b""))


def _fake_export_writes_file(_self, *, out_path, **_kwargs):
    _write_fake_png(out_path)


def test_drawio_image_01_default_page(monkeypatch):
    monkeypatch.setattr(DrawIoExporter, "export", _fake_export_writes_file)

    rst_input = """
.. drawio-image:: _assets/diagram.drawio
""".lstrip()

    project_config = ProjectConfig.default_config()
    try:
        html_output = RstToHtmlFragmentWriter(
            project_config=project_config,
            context_document=None,
            reference_path_override=FIXTURES_PATH,
        ).write(rst_input, use_cache=False)

        assert (
            str(html_output)
            == """\
<div class="document">
<img alt="_assets/diagram__pagerino.png" src="_assets/diagram__pagerino.png" style="height: 31vh;" />
</div>
"""
        )
        assert os.path.isfile(RENDERED_PNG_PATH)
    finally:
        if os.path.isfile(RENDERED_PNG_PATH):
            os.remove(RENDERED_PNG_PATH)


def test_drawio_image_02_explicit_page(monkeypatch):
    monkeypatch.setattr(DrawIoExporter, "export", _fake_export_writes_file)

    rst_input = """
.. drawio-image:: _assets/diagram.drawio
   :page: pagerino
""".lstrip()

    project_config = ProjectConfig.default_config()
    try:
        html_output = RstToHtmlFragmentWriter(
            project_config=project_config,
            context_document=None,
            reference_path_override=FIXTURES_PATH,
        ).write(rst_input, use_cache=False)

        assert "diagram__pagerino.png" in str(html_output)
    finally:
        if os.path.isfile(RENDERED_PNG_PATH):
            os.remove(RENDERED_PNG_PATH)


def test_drawio_image_03_missing_file():
    rst_input = """
.. drawio-image:: _assets/does_not_exist.drawio
""".lstrip()

    project_config = ProjectConfig.default_config()
    html_output, error = RstToHtmlFragmentWriter(
        project_config=project_config,
        context_document=None,
        reference_path_override=FIXTURES_PATH,
    ).write_with_validation(rst_input)
    assert html_output is None
    assert "file not found" in error


def test_drawio_image_06_explicit_limit(tmp_path, monkeypatch):
    # Stub only the final shell-out step, so the real py_drawio_tools logic for
    # resolving ":limit:" against the diagram (DrawIoExporter.export ->
    # _export_filtered -> _build_temp_file) runs for real.
    def _fake_private_export(_self, _file, _page, out_path):
        _write_fake_png(out_path)

    monkeypatch.setattr(DrawIoExporter, "_export", _fake_private_export)
    # DrawIoExporter's default temp_dir is a relative "temp" path: keep it
    # out of the repo by running from an isolated directory.
    monkeypatch.chdir(tmp_path)

    rst_input = """
.. drawio-image:: _assets/diagram.drawio
   :page: pagerino
   :limit: eERzdUeXhqdjQ1jmuvG7-1
""".lstrip()

    project_config = ProjectConfig.default_config()
    rendered_png_path = os.path.join(
        FIXTURES_PATH,
        "_assets",
        "diagram__pagerino__eerzduexhqdjq1jmuvg7-1.png",
    )
    try:
        html_output = RstToHtmlFragmentWriter(
            project_config=project_config,
            context_document=None,
            reference_path_override=FIXTURES_PATH,
        ).write(rst_input, use_cache=False)

        assert "diagram__pagerino__eerzduexhqdjq1jmuvg7-1.png" in str(
            html_output
        )
        assert os.path.isfile(rendered_png_path)
    finally:
        if os.path.isfile(rendered_png_path):
            os.remove(rendered_png_path)


def test_drawio_image_07_invalid_limit(tmp_path, monkeypatch):
    # No monkeypatching of the exporter: an unknown cell id is rejected by
    # py_drawio_tools' own lookup before anything would be shelled out to a real
    # binary. Still isolate the default relative "temp" dir from the repo.
    monkeypatch.chdir(tmp_path)

    rst_input = """
.. drawio-image:: _assets/diagram.drawio
   :limit: does-not-exist
""".lstrip()

    project_config = ProjectConfig.default_config()
    html_output, error = RstToHtmlFragmentWriter(
        project_config=project_config,
        context_document=None,
        reference_path_override=FIXTURES_PATH,
    ).write_with_validation(rst_input)
    assert html_output is None
    assert "failed to export" in error


def test_drawio_image_05_export_failure(monkeypatch):
    def _raise(_self, **_kwargs):
        raise ExportFailedError(1)

    monkeypatch.setattr(DrawIoExporter, "export", _raise)

    rst_input = """
.. drawio-image:: _assets/diagram.drawio
""".lstrip()

    project_config = ProjectConfig.default_config()
    html_output, error = RstToHtmlFragmentWriter(
        project_config=project_config,
        context_document=None,
        reference_path_override=FIXTURES_PATH,
    ).write_with_validation(rst_input)
    assert html_output is None
    assert "failed to export" in error
