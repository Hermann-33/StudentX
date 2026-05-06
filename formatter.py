"""Helpers that shape generated answers into document-ready sections."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from postprocessor import clean_generated_text, validate_generated_text
from utils import AssignmentSpec, QuestionAnswer


@dataclass(slots=True)
class ContentBlock:
    """One document block to be rendered into Word."""

    kind: str
    text: str


@dataclass(slots=True)
class DocumentSection:
    """Section with a title and ordered content blocks."""

    heading: str
    blocks: list[ContentBlock] = field(default_factory=list)


def build_sections(spec: AssignmentSpec, answers: list[QuestionAnswer]) -> list[DocumentSection]:
    """Convert answers into a set of document sections."""

    sections: list[DocumentSection] = []

    for index, answer in enumerate(answers, start=1):
        validation = validate_generated_text(answer.answer_text, question=answer.question)
        answer.answer_text = validation.cleaned_text
        if validation.issues:
            answer.warnings.extend(
                [f"Post-processing cleaned lingering output issue: {issue}" for issue in validation.issues]
            )

        heading = derive_section_heading(answer.question.question_id, index)
        section = DocumentSection(heading=heading, blocks=parse_answer_text(answer.answer_text))
        sections.append(section)

    return sections


def parse_answer_text(answer_text: str) -> list[ContentBlock]:
    """Parse simple markdown-like output into paragraphs and list items."""

    blocks: list[ContentBlock] = []
    normalized_text = clean_generated_text(answer_text)
    for raw_line in normalized_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if re.match(r"^[-*]\s+", line):
            blocks.append(ContentBlock(kind="bullet", text=re.sub(r"^[-*]\s+", "", line)))
            continue
        if re.match(r"^\d+\.\s+", line):
            blocks.append(ContentBlock(kind="number", text=re.sub(r"^\d+\.\s+", "", line)))
            continue
        if _looks_like_subheading(line):
            blocks.append(ContentBlock(kind="subheading", text=line.rstrip(":")))
            continue
        blocks.append(ContentBlock(kind="paragraph", text=line))
    return blocks


def derive_section_heading(question_id: str, index: int) -> str:
    """Convert raw question labels into clean Word headings."""

    normalized = question_id.strip().upper()
    if re.fullmatch(r"Q?\d+", normalized):
        number = re.sub(r"\D", "", normalized) or str(index)
        return f"Question {number}"
    return question_id.strip() or f"Question {index}"


def _looks_like_subheading(line: str) -> bool:
    if len(line) > 80:
        return False
    if line.endswith(":"):
        return True
    return line.isupper() and len(line.split()) <= 8
