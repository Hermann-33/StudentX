"""Word document creation with explicit formatting control."""

from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION_START
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Inches, Pt

from formatter import DocumentSection
from utils import AssignmentSpec, FormattingProfile


def write_docx(
    output_path: Path,
    spec: AssignmentSpec,
    sections: list[DocumentSection],
) -> None:
    """Write the final assignment response to a .docx file."""

    document = Document()
    _apply_page_setup(document, spec.format_profile)
    _apply_base_styles(document, spec.format_profile)

    if spec.format_profile.title_page_required:
        _write_title_page(document, spec)
        document.add_section(WD_SECTION_START.NEW_PAGE)
        _apply_page_setup(document, spec.format_profile)

    if not spec.format_profile.title_page_required:
        title_paragraph = document.add_paragraph()
        title_paragraph.style = document.styles["Title"]
        title_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        title_paragraph.add_run(spec.title)

    for section in sections:
        document.add_heading(section.heading, level=1)
        for block in section.blocks:
            if block.kind == "subheading":
                document.add_heading(block.text, level=2)
            elif block.kind == "bullet":
                paragraph = document.add_paragraph(style="List Bullet")
                paragraph.add_run(block.text)
            elif block.kind == "number":
                paragraph = document.add_paragraph(style="List Number")
                paragraph.add_run(block.text)
            else:
                paragraph = document.add_paragraph(style="Normal")
                paragraph.add_run(block.text)

    document.save(output_path)


def _write_title_page(document: Document, spec: AssignmentSpec) -> None:
    title = document.add_paragraph()
    title.style = document.styles["Title"]
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.add_run(spec.title)


def _apply_page_setup(document: Document, profile: FormattingProfile) -> None:
    section = document.sections[-1]
    margins = profile.margins_in
    section.top_margin = Inches(margins["top"])
    section.bottom_margin = Inches(margins["bottom"])
    section.left_margin = Inches(margins["left"])
    section.right_margin = Inches(margins["right"])

    page_size = profile.page_size.upper()
    if page_size == "LETTER":
        section.page_width = Inches(8.5)
        section.page_height = Inches(11)
    else:
        section.page_width = Inches(8.27)
        section.page_height = Inches(11.69)


def _apply_base_styles(document: Document, profile: FormattingProfile) -> None:
    normal_style = document.styles["Normal"]
    normal_style.font.name = profile.font_name
    _ensure_rfonts(normal_style)
    normal_style._element.rPr.rFonts.set(qn("w:eastAsia"), profile.font_name)
    normal_style.font.size = Pt(profile.font_size_pt)

    paragraph_format = normal_style.paragraph_format
    paragraph_format.line_spacing = profile.line_spacing
    paragraph_format.space_before = Pt(profile.spacing_before_pt)
    paragraph_format.space_after = Pt(profile.spacing_after_pt)
    paragraph_format.alignment = _map_alignment(profile.paragraph_alignment)

    for style_name in ["Title", "Heading 1", "Heading 2", "Heading 3", "List Bullet", "List Number"]:
        style = document.styles[style_name]
        style.font.name = profile.font_name
        _ensure_rfonts(style)
        style._element.rPr.rFonts.set(qn("w:eastAsia"), profile.font_name)

    document.styles["Heading 1"].font.size = Pt(profile.font_size_pt + 4)
    document.styles["Heading 2"].font.size = Pt(profile.font_size_pt + 2)
    document.styles["Heading 3"].font.size = Pt(profile.font_size_pt + 1)
    document.styles["Title"].font.size = Pt(profile.font_size_pt + 6)


def _map_alignment(value: str) -> WD_ALIGN_PARAGRAPH:
    mapping = {
        "left": WD_ALIGN_PARAGRAPH.LEFT,
        "center": WD_ALIGN_PARAGRAPH.CENTER,
        "right": WD_ALIGN_PARAGRAPH.RIGHT,
        "justify": WD_ALIGN_PARAGRAPH.JUSTIFY,
    }
    return mapping.get(value.lower(), WD_ALIGN_PARAGRAPH.JUSTIFY)


def _ensure_rfonts(style) -> None:
    rpr = style._element.get_or_add_rPr()
    if rpr.rFonts is None:
        rpr.get_or_add_rFonts()
