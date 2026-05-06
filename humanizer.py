"""Post-generation humanizer for polished student-style prose."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

import requests

from config import AppConfig
from postprocessor import validate_generated_text
from utils import AssignmentQuestion, AssignmentSpec


@dataclass(slots=True)
class HumanizerResult:
    """Humanizer output plus status for CLI reporting."""

    text: str
    changed: bool
    skipped: bool
    reason: str


class Humanizer:
    """Rewrite cleaned answers into more natural submission-ready prose."""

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

    def humanize_answer(
        self,
        spec: AssignmentSpec,
        question: AssignmentQuestion,
        cleaned_answer: str,
    ) -> HumanizerResult:
        """Humanize one cleaned answer and fall back safely on failure."""

        if not self.config.enable_humanizer:
            return HumanizerResult(
                text=cleaned_answer,
                changed=False,
                skipped=True,
                reason="Humanizer disabled",
            )

        if len(cleaned_answer) > self.config.humanizer_max_chars:
            return HumanizerResult(
                text=cleaned_answer,
                changed=False,
                skipped=True,
                reason=(
                    f"Answer exceeds HUMANIZER_MAX_CHARS ({self.config.humanizer_max_chars})"
                ),
            )

        if not cleaned_answer.strip():
            return HumanizerResult(
                text=cleaned_answer,
                changed=False,
                skipped=True,
                reason="Answer is empty",
            )

        required_markers = _required_markers(cleaned_answer)
        prompt = self._build_prompt(spec, question, cleaned_answer, required_markers)
        payload: dict[str, Any] = {
            "model": self.config.humanizer_model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are a careful rewrite editor for student assignments. "
                        "You improve naturalness and flow without changing meaning, facts, "
                        "structure, source-grounding, or required placeholders."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.15,
        }

        try:
            response = self._post_with_retries(payload)
            _raise_for_status(response)
            data = response.json()
            choices = data.get("choices") or []
            if not choices:
                return HumanizerResult(
                    text=cleaned_answer,
                    changed=False,
                    skipped=True,
                    reason=f"Humanizer response contained no choices: {data}",
                )
            rewritten = _coerce_message_content(choices[0]["message"]["content"]).strip()
        except Exception as exc:
            return HumanizerResult(
                text=cleaned_answer,
                changed=False,
                skipped=True,
                reason=f"Humanization failed: {exc}",
            )

        validation = _validate_humanized_output(
            original_text=cleaned_answer,
            rewritten_text=rewritten,
            question=question,
            required_markers=required_markers,
        )
        if not validation.ok:
            return HumanizerResult(
                text=cleaned_answer,
                changed=False,
                skipped=True,
                reason=validation.reason,
            )

        return HumanizerResult(
            text=validation.cleaned_text,
            changed=validation.cleaned_text != cleaned_answer,
            skipped=False,
            reason="Humanization complete",
        )

    def _build_prompt(
        self,
        spec: AssignmentSpec,
        question: AssignmentQuestion,
        cleaned_answer: str,
        required_markers: list[str],
    ) -> str:
        markers = required_markers or ["none"]
        return f"""
Rewrite the answer below so it sounds more natural, polished, and like a student assignment submission.

Required behavior:
- Preserve meaning exactly.
- Preserve factual and technical content.
- Preserve source-grounded claims and any caution about limited support.
- Preserve the answer's required structure and section purpose.
- Preserve these exact manual markers if present: {markers}
- Improve flow, transitions, sentence rhythm, and naturalness.
- Reduce repetitive AI-style phrasing where possible.
- Keep the tone academic and readable, not casual or theatrical.
- Return only the rewritten answer text.

Forbidden behavior:
- Do not add new facts, examples, citations, references, or claims.
- Do not make weakly supported content sound falsely certain.
- Do not remove required screenshot or manual-action markers.
- Do not add markdown syntax.
- Do not include notes to the student.
- Do not include meta commentary or explanations of your changes.
- Do not mention being an AI.
- Do not change the assignment meaning or question coverage.

Assignment title: {spec.title}
Question: {question.prompt}
Question instructions: {question.instructions}

Answer to rewrite:
{cleaned_answer}
""".strip()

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
            raise RuntimeError("Humanizer request could not be sent.")
        return last_response


@dataclass(slots=True)
class _HumanizerValidation:
    ok: bool
    cleaned_text: str
    reason: str


def _validate_humanized_output(
    original_text: str,
    rewritten_text: str,
    question: AssignmentQuestion,
    required_markers: list[str],
) -> _HumanizerValidation:
    if not rewritten_text.strip():
        return _HumanizerValidation(False, original_text, "Humanizer returned empty output")

    cleaned = validate_generated_text(rewritten_text, question=question).cleaned_text
    if not cleaned.strip():
        return _HumanizerValidation(False, original_text, "Humanizer output became empty after validation")

    for marker in required_markers:
        if marker not in cleaned:
            return _HumanizerValidation(
                False,
                original_text,
                f"Humanizer removed required marker: {marker}",
            )

    if len(cleaned) < max(80, int(len(original_text) * 0.45)):
        return _HumanizerValidation(
            False,
            original_text,
            "Humanizer output was much shorter than the cleaned answer",
        )

    validation = validate_generated_text(cleaned, question=question)
    if validation.issues:
        return _HumanizerValidation(
            False,
            original_text,
            f"Humanizer reintroduced invalid output: {', '.join(validation.issues)}",
        )

    return _HumanizerValidation(True, validation.cleaned_text, "Humanizer output accepted")


def _required_markers(text: str) -> list[str]:
    markers: list[str] = []
    for marker in ["Screenshot: To be inserted"]:
        if marker in text:
            markers.append(marker)
    return markers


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
            return "\n".join(parts)
    raise ValueError("Humanizer response content was not text.")
