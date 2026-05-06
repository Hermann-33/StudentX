"""Assignment brief analysis and structured requirement extraction."""

from __future__ import annotations

import time
from typing import Any

import requests

from config import (
    AppConfig,
    DEFAULT_ALIGNMENT,
    DEFAULT_CITATION_STYLE,
    DEFAULT_FONT_NAME,
    DEFAULT_FONT_SIZE,
    DEFAULT_LINE_SPACING,
    DEFAULT_PAGE_SIZE,
)
from utils import (
    AssignmentQuestion,
    AssignmentSpec,
    ExtractedDocument,
    FormattingProfile,
    extract_json_object,
)


class AssignmentAnalyzer:
    """Use the chat model to derive a structured assignment specification."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.session = requests.Session()
        self.session.headers.update(
            {
                "Authorization": f"Bearer {config.openrouter_api_key}",
                "Content-Type": "application/json",
                "HTTP-Referer": "https://local.assignment.cli",
                "X-Title": "StudentX Assignment CLI",
            }
        )

    def analyze(self, assignment_documents: list[ExtractedDocument]) -> AssignmentSpec:
        """Analyze assignment files and return a normalized assignment spec."""

        if not assignment_documents:
            raise ValueError("No assignment documents available for analysis.")

        assignment_text = "\n\n".join(
            f"FILE: {document.file_name}\n{document.full_text}" for document in assignment_documents
        )
        prompt = self._build_prompt(assignment_text)
        response_text = self._chat(prompt)
        parsed = extract_json_object(response_text)
        return self._normalize_spec(parsed)

    def _build_prompt(self, assignment_text: str) -> str:
        return f"""
Analyze the assignment brief text below and return exactly one JSON object.

Rules:
- Only use the assignment brief content.
- Detect title, questions/tasks, instructions, word count, citation style, document structure, and formatting requirements.
- If a requirement is missing or ambiguous, set a sensible default and add a warning.
- Convert formatting into explicit structured fields, not prose.
- Questions must be a list of objects with: question_id, prompt, instructions, target_word_count.
- format_profile must contain:
  font_name, font_size_pt, line_spacing, margins_in, paragraph_alignment,
  heading_levels_enabled, title_page_required, citation_style, page_size,
  native_list_formatting, spacing_before_pt, spacing_after_pt
- document_structure must be a list of section names or structural expectations.
- warnings must be a list of strings.

Defaults when missing:
- font_name: {DEFAULT_FONT_NAME}
- font_size_pt: {DEFAULT_FONT_SIZE}
- line_spacing: {DEFAULT_LINE_SPACING}
- paragraph_alignment: {DEFAULT_ALIGNMENT}
- page_size: {DEFAULT_PAGE_SIZE}
- citation_style: {DEFAULT_CITATION_STYLE}
- margins_in: {{"top": 1.0, "bottom": 1.0, "left": 1.0, "right": 1.0}}
- heading_levels_enabled: [1, 2, 3]
- title_page_required: false
- native_list_formatting: true
- spacing_before_pt: 0
- spacing_after_pt: 6

Return valid JSON only.

ASSIGNMENT TEXT:
{assignment_text}
""".strip()

    def _chat(self, prompt: str) -> str:
        payload: dict[str, Any] = {
            "model": self.config.openrouter_chat_model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are a precise assignment brief analyst. "
                        "Return strict JSON only."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
        }
        try:
            data = self._post_chat(payload)
        except RuntimeError:
            payload.pop("response_format", None)
            data = self._post_chat(payload)

        choices = data.get("choices") or []
        if not choices:
            raise ValueError(f"Chat response contained no choices: {data}")
        return _coerce_message_content(choices[0]["message"]["content"])

    def _post_chat(self, payload: dict[str, Any]) -> dict[str, Any]:
        response = self._post_with_retries(payload)
        _raise_for_status(response)
        return response.json()

    def _post_with_retries(self, payload: dict[str, Any]) -> requests.Response:
        wait_seconds = 5
        max_attempts = 5
        last_response: requests.Response | None = None

        for attempt in range(max_attempts):
            try:
                response = self.session.post(
                    f"{self.config.openrouter_base_url}/chat/completions",
                    json=payload,
                    timeout=self.config.request_timeout_seconds,
                )
                last_response = response
                if response.status_code not in {429, 502, 503, 504} or attempt == max_attempts - 1:
                    return response
            except requests.RequestException:
                if attempt == max_attempts - 1:
                    raise
            time.sleep(wait_seconds)
            wait_seconds = min(wait_seconds * 2, 30)

        if last_response is None:
            raise RuntimeError("Chat request could not be sent.")
        return last_response

    def _normalize_spec(self, parsed: dict[str, Any]) -> AssignmentSpec:
        format_profile_data = parsed.get("format_profile") or {}
        format_profile = FormattingProfile(
            font_name=str(format_profile_data.get("font_name") or DEFAULT_FONT_NAME),
            font_size_pt=int(format_profile_data.get("font_size_pt") or DEFAULT_FONT_SIZE),
            line_spacing=float(format_profile_data.get("line_spacing") or DEFAULT_LINE_SPACING),
            margins_in=_normalize_margins(format_profile_data.get("margins_in")),
            paragraph_alignment=str(
                format_profile_data.get("paragraph_alignment") or DEFAULT_ALIGNMENT
            ).lower(),
            heading_levels_enabled=_normalize_heading_levels(
                format_profile_data.get("heading_levels_enabled")
            ),
            title_page_required=bool(format_profile_data.get("title_page_required", False)),
            citation_style=str(
                format_profile_data.get("citation_style")
                or parsed.get("citation_style")
                or DEFAULT_CITATION_STYLE
            ),
            page_size=str(format_profile_data.get("page_size") or DEFAULT_PAGE_SIZE),
            native_list_formatting=bool(
                format_profile_data.get("native_list_formatting", True)
            ),
            spacing_before_pt=int(format_profile_data.get("spacing_before_pt") or 0),
            spacing_after_pt=int(format_profile_data.get("spacing_after_pt") or 6),
        )

        raw_questions = parsed.get("questions") or []
        questions: list[AssignmentQuestion] = []
        for index, item in enumerate(raw_questions, start=1):
            if not isinstance(item, dict):
                continue
            prompt = str(item.get("prompt", "")).strip()
            if not prompt:
                continue
            target_word_count = item.get("target_word_count")
            questions.append(
                AssignmentQuestion(
                    question_id=str(item.get("question_id") or f"Q{index}"),
                    prompt=prompt,
                    instructions=[
                        str(value).strip()
                        for value in item.get("instructions", [])
                        if str(value).strip()
                    ],
                    target_word_count=int(target_word_count)
                    if isinstance(target_word_count, (int, float))
                    else None,
                )
            )

        if not questions:
            questions = [
                AssignmentQuestion(
                    question_id="Q1",
                    prompt="Provide a complete response to the assignment brief.",
                )
            ]

        return AssignmentSpec(
            title=str(parsed.get("title") or "Assignment Response"),
            questions=questions,
            instructions=[
                str(item).strip()
                for item in parsed.get("instructions", [])
                if str(item).strip()
            ],
            word_count=_normalize_optional_int(parsed.get("word_count")),
            citation_style=str(parsed.get("citation_style") or DEFAULT_CITATION_STYLE),
            format_profile=format_profile,
            document_structure=[
                str(item).strip()
                for item in parsed.get("document_structure", [])
                if str(item).strip()
            ],
            warnings=[
                str(item).strip() for item in parsed.get("warnings", []) if str(item).strip()
            ],
        )


def _normalize_margins(value: Any) -> dict[str, float]:
    default = {"top": 1.0, "bottom": 1.0, "left": 1.0, "right": 1.0}
    if not isinstance(value, dict):
        return default
    return {
        "top": float(value.get("top", default["top"])),
        "bottom": float(value.get("bottom", default["bottom"])),
        "left": float(value.get("left", default["left"])),
        "right": float(value.get("right", default["right"])),
    }


def _normalize_heading_levels(value: Any) -> list[int]:
    if not isinstance(value, list):
        return [1, 2, 3]
    normalized = [int(level) for level in value if isinstance(level, (int, float))]
    return normalized or [1, 2, 3]


def _normalize_optional_int(value: Any) -> int | None:
    if isinstance(value, (int, float)):
        return int(value)
    return None


def _raise_for_status(response: requests.Response) -> None:
    try:
        response.raise_for_status()
    except requests.HTTPError as exc:
        message = response.text[:500]
        raise RuntimeError(f"OpenRouter request failed: {message}") from exc


def _coerce_message_content(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                parts.append(str(item.get("text", "")))
        if parts:
            return "\n".join(parts).strip()
    raise ValueError("Chat response content was not text.")
