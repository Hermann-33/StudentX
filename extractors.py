"""File extraction utilities for assignment and source documents."""

from __future__ import annotations

from pathlib import Path

import fitz
from docx import Document

from utils import ExtractedDocument, TextSegment, normalize_text


def extract_document(path: Path) -> ExtractedDocument:
    """Extract a supported file into structured text segments."""

    suffix = path.suffix.lower()
    if suffix == ".pdf":
        segments = _extract_pdf(path)
    elif suffix == ".docx":
        segments = _extract_docx(path)
    elif suffix == ".txt":
        segments = _extract_txt(path)
    else:
        raise ValueError(f"Unsupported file type: {path.suffix}")

    return ExtractedDocument(
        path=path,
        file_name=path.name,
        file_type=suffix.lstrip("."),
        segments=segments,
    )


def _extract_pdf(path: Path) -> list[TextSegment]:
    segments: list[TextSegment] = []
    with fitz.open(path) as pdf:
        for page_index, page in enumerate(pdf, start=1):
            text = normalize_text(page.get_text("text"))
            if text:
                segments.append(TextSegment(text=text, page_number=page_index))
    return segments


def _extract_docx(path: Path) -> list[TextSegment]:
    doc = Document(path)
    segments: list[TextSegment] = []

    for paragraph in doc.paragraphs:
        text = normalize_text(paragraph.text)
        if text:
            segments.append(TextSegment(text=text, section_hint=paragraph.style.name))

    for table_index, table in enumerate(doc.tables, start=1):
        rows: list[str] = []
        for row in table.rows:
            cells = [normalize_text(cell.text) for cell in row.cells if normalize_text(cell.text)]
            if cells:
                rows.append(" | ".join(cells))
        table_text = normalize_text("\n".join(rows))
        if table_text:
            segments.append(
                TextSegment(text=table_text, section_hint=f"Table {table_index}")
            )

    return segments


def _extract_txt(path: Path) -> list[TextSegment]:
    text = normalize_text(path.read_text(encoding="utf-8", errors="ignore"))
    return [TextSegment(text=text)] if text else []
