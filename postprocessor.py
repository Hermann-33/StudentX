"""Cleaning and validation for submission-ready assignment text."""

from __future__ import annotations

import re
from dataclasses import dataclass

from utils import AssignmentQuestion


FORBIDDEN_PATTERNS: list[tuple[str, str]] = [
    (r"(?im)^\s*note to student:?.*$", ""),
    (r"(?im)^\s*as an ai[^.\n]*[.\n]?", ""),
    (r"(?im)^\s*the provided evidence is insufficient[^.\n]*[.\n]?", ""),
    (r"(?im)^\s*the supplied evidence is insufficient[^.\n]*[.\n]?", ""),
    (r"(?im)^\s*this section should contain[^.\n]*[.\n]?", ""),
    (r"(?im)^\s*the following overview is provided[^.\n]*[.\n]?", ""),
    (r"(?im)^\s*cannot generate or embed actual screenshots[^.\n]*[.\n]?", ""),
    (r"(?im)^\s*you may use the following prompts[^.\n]*[.\n]?", ""),
    (r"(?im)^\s*if applicable\.?\s*$", ""),
    (r"(?im)^\s*note:.*$", ""),
    (r"(?im)^\s*note on evidence sufficiency\s*$", ""),
    (r"(?im)^\s*per assignment instructions,.*$", ""),
    (r"(?im)^\s*evidentiary limitation:.*$", ""),
    (r"(?im)^\s*the assignment requires a thorough comparison.*$", ""),
    (r"(?im)^\s*the provided source material offers substantive details only.*$", ""),
    (r"(?im)^\s*the retrieved evidence identifies.*$", ""),
    (r"(?im)^\s*similarly, while the source material lists.*$", ""),
    (r"(?im)^\s*the following reflection is strictly constrained.*$", ""),
    (r"(?im)^.*additional authoritative sources.*$", ""),
    (r"(?im)^\s*\(note:.*\)\s*$", ""),
]

PLACEHOLDER_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"\[\s*insert[^\]]*\]", re.IGNORECASE),
    re.compile(r"\[\s*brief explanation[^\]]*\]", re.IGNORECASE),
    re.compile(r"\[\s*screenshot[^\]]*\]", re.IGNORECASE),
    re.compile(r"\[\s*image[^\]]*\]", re.IGNORECASE),
    re.compile(r"\[\s*placeholder[^\]]*\]", re.IGNORECASE),
]

VALIDATION_PATTERNS: dict[str, re.Pattern[str]] = {
    "markdown_bold": re.compile(r"\*\*"),
    "markdown_italic": re.compile(r"(^|[\s(])\*[^*\s].*?\*($|[\s).,;:])"),
    "backticks": re.compile(r"`"),
    "placeholder_brackets": re.compile(r"\[(?:insert|brief explanation|placeholder|screenshot|image)[^\]]*\]", re.IGNORECASE),
    "ai_phrase": re.compile(r"\bas an ai\b", re.IGNORECASE),
    "note_to_student": re.compile(r"note to student", re.IGNORECASE),
    "insufficient_evidence": re.compile(r"provided evidence is insufficient", re.IGNORECASE),
    "scaffold_text": re.compile(
        r"(this section should contain|the following overview is provided|you may use the following prompts)",
        re.IGNORECASE,
    ),
}


@dataclass(slots=True)
class ValidationResult:
    """Result of validating cleaned generated text."""

    cleaned_text: str
    issues: list[str]


def clean_generated_text(text: str, question: AssignmentQuestion | None = None) -> str:
    """Remove markdown and meta scaffolding while preserving real answer content."""

    cleaned = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    cleaned = _strip_markdown(cleaned)

    for pattern, replacement in FORBIDDEN_PATTERNS:
        cleaned = re.sub(pattern, replacement, cleaned)

    for pattern in PLACEHOLDER_PATTERNS:
        cleaned = pattern.sub(_placeholder_replacement(question), cleaned)

    cleaned = re.sub(r"(?im)^\s*(overview|explanation|analysis):\s*$", "", cleaned)
    cleaned = re.sub(r"(?im)^\s*references?:\s*if applicable\s*$", "References", cleaned)
    cleaned = re.sub(r"(?im)^\s*references\s*\(if applicable\)\s*$", "References", cleaned)
    cleaned = re.sub(r"(?im)^\s*question\s+\d+\s*:\s*$", "", cleaned)
    cleaned = re.sub(r"(?im)^\s*q\d+\s*:\s*$", "", cleaned)
    cleaned = re.sub(r"(?im)^\s*command\s+\d+:\s*$", "", cleaned)
    cleaned = re.sub(r"(?im)^\s*screenshot:\s*$", "Screenshot: To be inserted", cleaned)
    cleaned = re.sub(r"(?im)^\s*explanation:\s*\[[^\]]+\]\s*$", "", cleaned)
    cleaned = re.sub(r"[ \t]+", " ", cleaned)
    cleaned = re.sub(r"\n[ \t]+", "\n", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    cleaned = re.sub(r"\n\s*([,.;:])", r"\1", cleaned)
    cleaned = cleaned.strip()
    return cleaned


def validate_generated_text(text: str, question: AssignmentQuestion | None = None) -> ValidationResult:
    """Validate output and apply one more cleaning pass if needed."""

    cleaned = clean_generated_text(text, question=question)
    issues = [name for name, pattern in VALIDATION_PATTERNS.items() if pattern.search(cleaned)]

    if issues:
        cleaned = _final_cleanup(cleaned, question=question)
        issues = [name for name, pattern in VALIDATION_PATTERNS.items() if pattern.search(cleaned)]

    return ValidationResult(cleaned_text=cleaned, issues=issues)


def _final_cleanup(text: str, question: AssignmentQuestion | None = None) -> str:
    cleaned = text
    cleaned = re.sub(r"\*\*(.*?)\*\*", r"\1", cleaned)
    cleaned = re.sub(r"(?<!\*)\*(?!\s)(.*?)(?<!\s)\*(?!\*)", r"\1", cleaned)
    cleaned = cleaned.replace("`", "")
    cleaned = re.sub(r"\[[^\]]+\]", _placeholder_replacement(question), cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def _strip_markdown(text: str) -> str:
    cleaned = text
    cleaned = re.sub(r"\*\*(.*?)\*\*", r"\1", cleaned)
    cleaned = re.sub(r"(?<!\*)\*(?!\s)(.*?)(?<!\s)\*(?!\*)", r"\1", cleaned)
    cleaned = cleaned.replace("`", "")
    cleaned = re.sub(r"^#{1,6}\s+", "", cleaned, flags=re.MULTILINE)
    return cleaned


def _placeholder_replacement(question: AssignmentQuestion | None) -> str:
    if question and _looks_like_screenshot_request(question):
        return "Screenshot: To be inserted"
    return ""


def _looks_like_screenshot_request(question: AssignmentQuestion) -> bool:
    combined = " ".join([question.prompt, *question.instructions]).lower()
    keywords = ["screenshot", "screen shot", "command", "cmd", "powershell", "terminal"]
    return any(keyword in combined for keyword in keywords)
