import os
import struct
import subprocess
import zlib
from pathlib import Path

import pytest
from py_drawio_tools import SETTINGS
from py_drawio_tools.cache import CacheFile
from py_drawio_tools.exporter import DrawIoExporter, ExportFailedError

from strictdoc.core.project_config import ProjectConfig
from strictdoc.formats.rst.rst_to_html_fragment_writer import (
    RstToHtmlFragmentWriter,
)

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
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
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
            Path(RENDERED_PNG_PATH).unlink()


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
            Path(RENDERED_PNG_PATH).unlink()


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
            Path(rendered_png_path).unlink()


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


def test_drawio_image_08_invalid_page(tmp_path, monkeypatch):
    # No monkeypatching of the exporter: py_drawio_tools rejects an unknown
    # page name before it starts draw.io. Isolate the relative "temp" dir.
    monkeypatch.chdir(tmp_path)

    rst_input = """
.. drawio-image:: _assets/diagram.drawio
   :page: does-not-exist
""".lstrip()

    project_config = ProjectConfig.default_config()
    html_output, error = RstToHtmlFragmentWriter(
        project_config=project_config,
        context_document=None,
        reference_path_override=FIXTURES_PATH,
    ).write_with_validation(rst_input)
    assert html_output is None
    assert "failed to export" in error


def test_drawio_image_09_compressed_diagram():
    # py_drawio_tools reads only uncompressed diagrams. The fixture stores its
    # page compressed, the way draw.io does with the "Compressed" option.
    rst_input = """
.. drawio-image:: _assets/diagram_compressed.drawio
""".lstrip()

    project_config = ProjectConfig.default_config()
    html_output, error = RstToHtmlFragmentWriter(
        project_config=project_config,
        context_document=None,
        reference_path_override=FIXTURES_PATH,
    ).write_with_validation(rst_input)
    assert html_output is None
    assert "cannot read '_assets/diagram_compressed.drawio'" in error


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


def test_drawio_image_10_default_export_scale(monkeypatch):
    exported_qualities = []

    def _fake_export(self_, *, out_path, **_kwargs):
        exported_qualities.append(self_._quality)
        _write_fake_png(out_path)

    monkeypatch.setattr(DrawIoExporter, "export", _fake_export)

    rst_input = """
.. drawio-image:: _assets/diagram.drawio
""".lstrip()

    project_config = ProjectConfig.default_config()
    try:
        RstToHtmlFragmentWriter(
            project_config=project_config,
            context_document=None,
            reference_path_override=FIXTURES_PATH,
        ).write(rst_input, use_cache=False)

        assert exported_qualities == [5]
        assert os.path.isfile(RENDERED_PNG_PATH)
    finally:
        if os.path.isfile(RENDERED_PNG_PATH):
            Path(RENDERED_PNG_PATH).unlink()


def test_drawio_image_11_explicit_export_scale(monkeypatch):
    exported_qualities = []

    def _fake_export(self_, *, out_path, **_kwargs):
        exported_qualities.append(self_._quality)
        _write_fake_png(out_path)

    monkeypatch.setattr(DrawIoExporter, "export", _fake_export)

    rst_input = """
.. drawio-image:: _assets/diagram.drawio
   :export_scale: 2
""".lstrip()

    project_config = ProjectConfig.default_config()
    rendered_png_path = os.path.join(
        FIXTURES_PATH, "_assets", "diagram__pagerino__s2.png"
    )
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
<img alt="_assets/diagram__pagerino__s2.png" src="_assets/diagram__pagerino__s2.png" style="height: 31vh;" />
</div>
"""
        )
        assert exported_qualities == [2]
        assert os.path.isfile(rendered_png_path)
        assert not os.path.isfile(RENDERED_PNG_PATH)
    finally:
        if os.path.isfile(rendered_png_path):
            Path(rendered_png_path).unlink()


@pytest.mark.parametrize("export_scale", ["0", "-1", "abc", "2.5"])
def test_drawio_image_12_invalid_export_scale(monkeypatch, export_scale):
    def _fail_export(_self, **_kwargs):
        raise AssertionError("export must not run for an invalid scale")

    monkeypatch.setattr(DrawIoExporter, "export", _fail_export)

    rst_input = f"""
.. drawio-image:: _assets/diagram.drawio
   :export_scale: {export_scale}
""".lstrip()

    project_config = ProjectConfig.default_config()
    html_output, error = RstToHtmlFragmentWriter(
        project_config=project_config,
        context_document=None,
        reference_path_override=FIXTURES_PATH,
    ).write_with_validation(rst_input)
    assert html_output is None
    assert 'Error in "drawio-image" directive' in error


def test_drawio_image_13_export_scale_change_bypasses_export_cache(
    tmp_path, monkeypatch
):
    # Turn on the py_drawio_tools export cache and stub only the draw.io
    # process, so that the real skip logic in DrawIoExporter._export runs.
    cache_file_location = tmp_path / ".py_drawio_tools_cache"
    monkeypatch.setattr(SETTINGS, "use_cache", True)
    monkeypatch.setattr(SETTINGS, "cache_file", CacheFile.new())
    monkeypatch.setattr(SETTINGS, "cache_file_location", cache_file_location)

    drawio_scales = []

    def _fake_drawio(args, **_kwargs):
        drawio_scales.append(args[args.index("-s") + 1])
        _write_fake_png(args[args.index("-o") + 1])
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr("py_drawio_tools.exporter.subprocess.run", _fake_drawio)

    rendered_png_path_s2 = os.path.join(
        FIXTURES_PATH, "_assets", "diagram__pagerino__s2.png"
    )

    def _render(rst_input):
        RstToHtmlFragmentWriter(
            project_config=ProjectConfig.default_config(),
            context_document=None,
            reference_path_override=FIXTURES_PATH,
        ).write(rst_input, use_cache=False)

    try:
        _render(".. drawio-image:: _assets/diagram.drawio\n")
        _render(
            ".. drawio-image:: _assets/diagram.drawio\n   :export_scale: 2\n"
        )
        # The cache skips a repeated export at the same scale.
        _render(
            ".. drawio-image:: _assets/diagram.drawio\n   :export_scale: 2\n"
        )

        assert drawio_scales == ["5", "2"]
        assert os.path.isfile(RENDERED_PNG_PATH)
        assert os.path.isfile(rendered_png_path_s2)
    finally:
        for path_ in (RENDERED_PNG_PATH, rendered_png_path_s2):
            if os.path.isfile(path_):
                Path(path_).unlink()
