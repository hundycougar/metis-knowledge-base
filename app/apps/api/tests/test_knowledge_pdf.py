from __future__ import annotations

from pathlib import Path
from uuid import UUID

import pytest

from personal_assistant_api.core import ValidationError
from personal_assistant_api.knowledge_pdf import (
    PLUGIN_IMAGE_PATH,
    _image_fetcher,
    document_html,
    export_document_pdf,
    pdf_filename,
    render_document_pdf,
)

DOC_ID = UUID("1b2c3d4e-0000-4000-8000-000000000000")
# 1x1 transparent PNG
PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082"
)


def _weasyprint_available() -> bool:
    try:
        import weasyprint  # noqa: F401
    except OSError:  # pango missing on this host; the api image has it
        return False
    return True


needs_weasyprint = pytest.mark.skipif(
    not _weasyprint_available(), reason="WeasyPrint system libraries (pango) not installed"
)


def test_document_html_escapes_title_and_drops_raw_html() -> None:
    html = document_html(
        'Q3 <plan> & "notes"', "# H\n\n<script>alert(1)</script>\n\n| a | b |\n|---|---|\n| 1 | 2 |"
    )

    assert "<title>Q3 &lt;plan&gt; &amp; &quot;notes&quot;</title>" in html
    assert "<script>" not in html
    assert "<table>" in html


def test_pdf_filename_is_stable_and_safe() -> None:
    assert (
        pdf_filename("Amazon Connect: CTR costs!", DOC_ID)
        == "amazon-connect-ctr-costs-1b2c3d4e.pdf"
    )
    assert pdf_filename("../../etc/passwd", DOC_ID) == "etc-passwd-1b2c3d4e.pdf"
    assert pdf_filename("", DOC_ID) == "note-1b2c3d4e.pdf"


def test_image_fetcher_serves_only_plugin_images(tmp_path: Path) -> None:
    (tmp_path / "pic.png").write_bytes(PNG)
    fetch = _image_fetcher(tmp_path)
    base = "https://metis.invalid" + PLUGIN_IMAGE_PATH

    assert fetch(base + "pic.png") == {"string": PNG, "mime_type": "image/png"}
    for refused in (
        "https://example.com/pic.png",
        "file:///etc/passwd",
        base + "..%2Fsecret.png",
        base + "missing.png",
    ):
        with pytest.raises(ValueError):
            fetch(refused)
    with pytest.raises(ValueError):
        _image_fetcher(None)(base + "pic.png")


def test_export_requires_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("METIS_PDF_EXPORT_DIR", raising=False)

    with pytest.raises(ValidationError):
        export_document_pdf(DOC_ID, "Title", "Body")


@needs_weasyprint
def test_export_writes_pdf_and_reports_host_media_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    images = tmp_path / "images"
    images.mkdir()
    (images / "pic.png").write_bytes(PNG)
    exports = tmp_path / "exports"
    exports.mkdir()
    monkeypatch.setenv("METIS_PDF_EXPORT_DIR", str(exports))
    monkeypatch.setenv("METIS_PDF_EXPORT_HOST_DIR", "/host/metis-pdf")
    monkeypatch.setenv("METIS_PLUGIN_IMAGE_DIR", str(images))

    result = export_document_pdf(
        DOC_ID,
        "Trip plan",
        f"# Day 1\n\n- fly\n- **hotel**\n\n![pic]({PLUGIN_IMAGE_PATH}pic.png)\n\n![x](https://example.com/x.png)",
    )

    written = exports / "trip-plan-1b2c3d4e.pdf"
    assert written.read_bytes().startswith(b"%PDF")
    assert result["bytes"] == written.stat().st_size
    assert result["media"] == "MEDIA:/host/metis-pdf/trip-plan-1b2c3d4e.pdf"
    assert b"/Subtype /Image" in written.read_bytes()


@needs_weasyprint
def test_render_document_pdf_returns_filename_and_bytes_without_writing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("METIS_PDF_EXPORT_DIR", raising=False)
    monkeypatch.setenv("METIS_PLUGIN_IMAGE_DIR", str(tmp_path))
    (tmp_path / "pic.png").write_bytes(PNG)

    name, data = render_document_pdf(DOC_ID, "Trip plan", f"![p]({PLUGIN_IMAGE_PATH}pic.png)")

    assert name == "trip-plan-1b2c3d4e.pdf"
    assert data.startswith(b"%PDF")
    assert b"/Subtype /Image" in data
