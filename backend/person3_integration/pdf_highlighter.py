"""PDF page rendering and source highlighting using PyMuPDF and Member 1 bounding boxes."""

from __future__ import annotations

import io
from typing import Any, Iterable, Optional

import pymupdf
from PIL import Image, ImageDraw


def _clamp_box(bbox: dict[str, Any], zoom: float, width: int, height: int) -> Optional[tuple[int, int, int, int]]:
    try:
        x0 = max(0, int(round(float(bbox["x0"]) * zoom)) - 2)
        y0 = max(0, int(round(float(bbox["y0"]) * zoom)) - 2)
        x1 = min(width, int(round(float(bbox["x1"]) * zoom)) + 2)
        y1 = min(height, int(round(float(bbox["y1"]) * zoom)) + 2)
        if x1 > x0 and y1 > y0:
            return (x0, y0, x1, y1)
    except (KeyError, TypeError, ValueError):
        return None
    return None


def _draw_overlay_boxes(
    image: Image.Image,
    boxes: Iterable[dict[str, Any]],
    *,
    zoom: float,
    fill_rgba: tuple[int, int, int, int],
    outline_rgba: tuple[int, int, int, int],
    outline_width: int = 2,
) -> tuple[Image.Image, int]:
    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    drawn = 0
    for box in boxes:
        rect = _clamp_box(box, zoom, image.width, image.height)
        if rect is None:
            continue
        draw.rectangle(rect, fill=fill_rgba, outline=outline_rgba, width=outline_width)
        drawn += 1
    if drawn == 0:
        return image, 0
    combined = Image.alpha_composite(image.convert("RGBA"), overlay)
    return combined.convert("RGB"), drawn


def _search_clause_snippets(page: pymupdf.Page, text: str) -> list[dict[str, float]]:
    """Fallback PyMuPDF text search when structured bboxes are unavailable."""
    cleaned = " ".join((text or "").split())
    if not cleaned:
        return []
    candidates = [cleaned[:120], cleaned[:60]]
    for sentence in cleaned.split("."):
        s = sentence.strip()
        if len(s) >= 20:
            candidates.append(s[:100])
    boxes: list[dict[str, float]] = []
    for snippet in candidates:
        if len(snippet) < 12:
            continue
        rects = page.search_for(snippet)
        if rects:
            for r in rects[:6]:
                boxes.append({"x0": r.x0, "y0": r.y0, "x1": r.x1, "y1": r.y1})
            break
    return boxes


def render_page_thumbnail(pdf_bytes: bytes, page_number: int, zoom: float = 1.6) -> bytes:
    """Render a 1-based PDF page cleanly to PNG bytes."""
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
        if not 1 <= page_number <= doc.page_count:
            raise ValueError(f"Page {page_number} out of range (1..{doc.page_count}).")
        pix = doc[page_number - 1].get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
        return pix.tobytes("png")


def render_highlighted_page(
    pdf_bytes: bytes,
    page_number: int,
    *,
    clause_source_locations: Optional[list[dict[str, Any]]] = None,
    entity_bboxes: Optional[list[dict[str, Any]]] = None,
    fallback_search_text: Optional[str] = None,
    zoom: float = 1.8,
) -> tuple[bytes, bool]:
    """Render a 1-based PDF page with source highlights when coordinates exist.

    Returns ``(png_bytes, highlight_applied)``. Never fabricates fake page numbers
    or bounding boxes.
    """
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
        if not 1 <= page_number <= doc.page_count:
            raise ValueError(f"Page {page_number} out of range (1..{doc.page_count}).")
        page = doc[page_number - 1]
        pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
        image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)

        clause_boxes: list[dict[str, Any]] = []
        for loc in clause_source_locations or []:
            if loc.get("page_number") == page_number and loc.get("bbox"):
                clause_boxes.append(loc["bbox"])

        ent_boxes: list[dict[str, Any]] = []
        for item in entity_bboxes or []:
            if item.get("page_number") == page_number:
                ent_boxes.extend(item.get("bboxes") or [])

        # Fallback: PyMuPDF search on the exact page if no structured boxes matched.
        if not clause_boxes and not ent_boxes and fallback_search_text:
            clause_boxes = _search_clause_snippets(page, fallback_search_text)

        highlighted = False
        if clause_boxes:
            image, count = _draw_overlay_boxes(
                image,
                clause_boxes,
                zoom=zoom,
                fill_rgba=(59, 130, 246, 38),     # soft blue fill
                outline_rgba=(30, 64, 175, 190), # dark blue outline
                outline_width=2,
            )
            highlighted = highlighted or count > 0

        if ent_boxes:
            image, count = _draw_overlay_boxes(
                image,
                ent_boxes,
                zoom=zoom,
                fill_rgba=(245, 158, 11, 58),    # soft amber highlight for amounts/rates
                outline_rgba=(180, 83, 9, 220),
                outline_width=2,
            )
            highlighted = highlighted or count > 0

        buf = io.BytesIO()
        image.save(buf, format="PNG")
        return buf.getvalue(), highlighted
