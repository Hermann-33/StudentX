"""Shared models and helper utilities."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any


SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt"}


@dataclass(slots=True)
class TextSegment:
    """A traceable chunk of extracted text from an input document."""

    text: str
    page_number: int | None = None
    section_hint: str | None = None


@dataclass(slots=True)
class ExtractedDocument:
    """Normalized representation of a local file."""

    path: Path
    file_name: str
    file_type: str
    segments: list[TextSegment]

    @property
    def full_text(self) -> str:
        return "\n\n".join(segment.text for segment in self.segments if segment.text.strip())


@dataclass(slots=True)
class AssignmentQuestion:
    """One detected question/task from the assignment brief."""

    question_id: str
    prompt: str
    instructions: list[str] = field(default_factory=list)
    target_word_count: int | None = None


@dataclass(slots=True)
class FormattingProfile:
    """Structured formatting configuration for the output document."""

    font_name: str = "Times New Roman"
    font_size_pt: int = 12
    line_spacing: float = 1.5
    margins_in: dict[str, float] = field(
        default_factory=lambda: {
            "top": 1.0,
            "bottom": 1.0,
            "left": 1.0,
            "right": 1.0,
        }
    )
    paragraph_alignment: str = "justify"
    heading_levels_enabled: list[int] = field(default_factory=lambda: [1, 2, 3])
    title_page_required: bool = False
    citation_style: str = "unspecified"
    page_size: str = "A4"
    native_list_formatting: bool = True
    spacing_before_pt: int = 0
    spacing_after_pt: int = 6


@dataclass(slots=True)
class AssignmentSpec:
    """Structured assignment instructions extracted from assignment files."""

    title: str
    questions: list[AssignmentQuestion]
    instructions: list[str]
    word_count: int | None
    citation_style: str
    format_profile: FormattingProfile
    document_structure: list[str]
    warnings: list[str] = field(default_factory=list)


@dataclass(slots=True)
class SourceChunk:
    """Chunk prepared for retrieval."""

    chunk_id: str
    text: str
    source_file: str
    page_number: int | None
    chunk_index: int


@dataclass(slots=True)
class RetrievedChunk:
    """Retrieved chunk with similarity score."""

    chunk: SourceChunk
    score: float


@dataclass(slots=True)
class QuestionAnswer:
    """Generated answer plus supporting retrieval details."""

    question: AssignmentQuestion
    answer_text: str
    retrieved_chunks: list[RetrievedChunk]
    warnings: list[str] = field(default_factory=list)


@dataclass(slots=True)
class QuestionReview:
    """User-facing review and next-step guidance for one answer."""

    question_id: str
    heading: str
    completion_status: str
    source_coverage: str
    manual_action_required: bool
    manual_action_instructions: str
    ai_comment: str


def ensure_directories(paths: list[Path]) -> None:
    """Create required directories if they do not already exist."""

    for path in paths:
        path.mkdir(parents=True, exist_ok=True)


def list_supported_files(directory: Path) -> list[Path]:
    """List supported files within a directory."""

    if not directory.exists():
        raise FileNotFoundError(f"Missing required folder: {directory}")

    return [
        path
        for path in sorted(directory.iterdir())
        if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS
    ]


def normalize_text(text: str) -> str:
    """Normalize extracted text for downstream processing."""

    text = text.replace("\u00a0", " ")
    text = re.sub(r"\r\n?", "\n", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_json_object(raw_text: str) -> dict[str, Any]:
    """Extract a JSON object from an LLM response."""

    raw_text = raw_text.strip()
    if raw_text.startswith("```"):
        raw_text = re.sub(r"^```(?:json)?\s*", "", raw_text)
        raw_text = re.sub(r"\s*```$", "", raw_text)

    try:
        return json.loads(raw_text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", raw_text, flags=re.DOTALL)
        if not match:
            raise ValueError("No JSON object found in model response.")
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError as exc:
            raise ValueError("Malformed JSON returned by model.") from exc


def timestamp_slug() -> str:
    """Return a filesystem-safe timestamp."""

    return datetime.now().strftime("%Y%m%d_%H%M%S")


def build_output_paths(answers_dir: Path, title_hint: str) -> tuple[Path, Path]:
    """Build timestamped output paths."""

    safe_title = slugify(title_hint) or "assignment_answer"
    stamp = timestamp_slug()
    return (
        answers_dir / f"{safe_title}_{stamp}.docx",
        answers_dir / f"assignment_comments_{stamp}.txt",
    )


def slugify(value: str) -> str:
    """Convert arbitrary text into a safe file name fragment."""

    value = value.lower().strip()
    value = re.sub(r"[^a-z0-9]+", "_", value)
    return value.strip("_")


def to_pretty_json(data: Any) -> str:
    """Serialize data for debug output."""

    return json.dumps(data, indent=2, ensure_ascii=True)


def dataclass_to_dict(instance: Any) -> dict[str, Any]:
    """Safely convert a dataclass instance into a dictionary."""

    return asdict(instance)
