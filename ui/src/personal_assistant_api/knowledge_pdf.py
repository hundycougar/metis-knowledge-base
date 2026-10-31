"""Render a knowledge document to a PDF file that Hermes can attach to a message.

Markdown goes through markdown-it with raw HTML disabled. WeasyPrint may load only
images from the dashboard plugin's image store (mounted read-only); every other URL
is refused, so rendering never touches the network. The file is written to an export
directory shared with the host, and the result carries the host path in Hermes's
``MEDIA:<path>`` attachment form.
"""

from __future__ import annotations

import os
import re
from html import escape
from pathlib import Path
from uuid import UUID

from markdown_it import MarkdownIt

from personal_assistant_api.core import ValidationError

PLUGIN_IMAGE_PATH = "/api/plugins/personal-assistant/image/"
_BASE_URL = "https://metis.invalid/"
_IMAGE_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".svg": "image/svg+xml",
}

_CSS = """
@page { size: Letter; margin: 18mm; }
body { font-family: "DejaVu Sans", sans-serif; font-size: 10.5pt; line-height: 1.55; color: #111; }
h1.doc-title { font-size: 20pt; margin: 0 0 12pt; }
h1 { font-size: 16pt; } h2 { font-size: 13.5pt; } h3 { font-size: 12pt; }
h1, h2, h3, h4 { line-height: 1.3; margin: 14pt 0 4pt; break-after: avoid; }
p { margin: 0 0 6pt; }
ul, ol { margin: 0 0 6pt; padding-left: 18pt; }
blockquote { margin: 6pt 0; padding: 0 10pt; border-left: 2.5pt solid #aab6ff; color: #444;
  font-style: italic; }
code { font-family: "DejaVu Sans Mono", monospace; font-size: 9pt; background: #f0f0f0;
  padding: 0 2pt; border-radius: 2pt; }
pre { background: #f0f0f0; padding: 7pt 9pt; border-radius: 4pt; white-space: pre-wrap;
  break-inside: avoid; }
pre code { background: none; padding: 0; }
table { border-collapse: collapse; width: 100%; margin: 6pt 0; font-size: 9.5pt; }
th, td { border: 0.75pt solid #bbb; padding: 4pt 6pt; text-align: left; vertical-align: top; }
th { background: #f2f2f2; }
tr { break-inside: avoid; }
img { max-width: 100%; }
hr { border: 0; border-top: 0.75pt solid #ccc; margin: 10pt 0; }
"""

_markdown = MarkdownIt("commonmark", {"html": False}).enable("table").enable("strikethrough")


def document_html(title: str, markdown: str) -> str:
    """Standalone HTML for one document: escaped title, then the rendered body."""
    return (
        '<!doctype html><html><head><meta charset="utf-8">'
        f"<title>{escape(title)}</title><style>{_CSS}</style></head><body>"
        f'<h1 class="doc-title">{escape(title)}</h1>{_markdown.render(markdown or "")}'
        "</body></html>"
    )


def _image_fetcher(image_dir: Path | None):
    prefix = _BASE_URL.rstrip("/") + PLUGIN_IMAGE_PATH

    def fetch(url: str, *args: object, **kwargs: object) -> dict[str, object]:
        name = url[len(prefix) :] if url.startswith(prefix) else ""
        suffix = Path(name).suffix.lower()
        if image_dir is None or not re.fullmatch(r"[0-9A-Za-z_.-]+", name) or ".." in name:
            raise ValueError(f"PDF export loads only Metis plugin images, not {url}")
        target = image_dir / name
        if suffix not in _IMAGE_TYPES or not target.is_file():
            raise ValueError(f"image not found: {name}")
        return {"string": target.read_bytes(), "mime_type": _IMAGE_TYPES[suffix]}

    return fetch


def render_pdf(title: str, markdown: str, image_dir: Path | None = None) -> bytes:
    from weasyprint import HTML

    html = HTML(
        string=document_html(title, markdown),
        base_url=_BASE_URL,
        url_fetcher=_image_fetcher(image_dir),
    )
    return html.write_pdf()


def pdf_filename(title: str, document_id: UUID) -> str:
    """Stable per document, so re-exports overwrite instead of piling up."""
    slug = re.sub(r"[^a-z0-9]+", "-", (title or "").lower()).strip("-")[:60] or "note"
    return f"{slug}-{str(document_id)[:8]}.pdf"


def render_document_pdf(document_id: UUID, title: str, markdown: str) -> tuple[str, bytes]:
    """Filename and PDF bytes, with plugin images from METIS_PLUGIN_IMAGE_DIR when set."""
    image_dir = os.environ.get("METIS_PLUGIN_IMAGE_DIR", "").strip()
    data = render_pdf(title, markdown, Path(image_dir) if image_dir else None)
    return pdf_filename(title, document_id), data


def export_document_pdf(document_id: UUID, title: str, markdown: str) -> dict[str, object]:
    """Write the PDF to METIS_PDF_EXPORT_DIR; report it under METIS_PDF_EXPORT_HOST_DIR."""
    export_dir = os.environ.get("METIS_PDF_EXPORT_DIR", "").strip()
    host_dir = os.environ.get("METIS_PDF_EXPORT_HOST_DIR", "").strip() or export_dir
    if not export_dir:
        raise ValidationError("PDF export is not configured (METIS_PDF_EXPORT_DIR)")
    name, data = render_document_pdf(document_id, title, markdown)
    target = Path(export_dir) / name
    target.write_bytes(data)
    target.chmod(0o644)
    host_path = str(Path(host_dir) / name)
    return {
        "document_id": str(document_id),
        "filename": name,
        "bytes": len(data),
        "path": host_path,
        "media": f"MEDIA:{host_path}",
    }
