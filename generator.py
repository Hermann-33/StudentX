"""Answer generation using retrieved evidence and OpenRouter chat models."""

from __future__ import annotations

import time
from typing import Any

import requests

from config import AppConfig
from utils import AssignmentQuestion, AssignmentSpec, RetrievedChunk


class AnswerGenerator:
    """Generate grounded answers for assignment questions."""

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

    def generate_answer(
        self,
        spec: AssignmentSpec,
        question: AssignmentQuestion,
        retrieved_chunks: list[RetrievedChunk],
    ) -> str:
        """Generate one answer grounded in retrieved evidence."""

        evidence = self._format_evidence(retrieved_chunks)
        prompt = f"""
Write the final submission-ready answer for the assignment question below.

Non-negotiable rules:
- Write only the final answer content.
- Write in polished student assignment prose.
- Do not include markdown syntax.
- Do not include notes to the student, rubric commentary, or writer instructions.
- Do not include placeholders for screenshots or images.
- Do not mention being an AI, missing evidence, limitations, or what the answer is doing.
- Do not use bullet points unless the assignment explicitly requires a list.
- Prefer natural paragraphs unless the question clearly calls for lists or commands.
- Do not fabricate references, quotations, statistics, or unsupported claims.
- Use the retrieved material as the basis for the answer, but do not say "based on the provided materials" unless it is naturally necessary.
- If the question is reflective, write it as a genuine student reflection and first person is allowed.
- If screenshots are required but unavailable, use only the exact line: Screenshot: To be inserted

Assignment title: {spec.title}
Overall instructions: {spec.instructions}
Document structure guidance: {spec.document_structure}
Citation style: {spec.citation_style}
Question ID: {question.question_id}
Question: {question.prompt}
Question instructions: {question.instructions}
Target word count: {question.target_word_count or spec.word_count or "not specified"}

Retrieved evidence:
{evidence}
""".strip()

        payload: dict[str, Any] = {
            "model": self.config.openrouter_chat_model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are writing the final text of a student assignment for submission. "
                        "Return polished answer prose only, with no markdown, no meta commentary, "
                        "no placeholders, and no self-reference."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.2,
        }
        response = self._post_with_retries(payload)
        _raise_for_status(response)
        data = response.json()
        choices = data.get("choices") or []
        if not choices:
            raise ValueError(f"Chat response contained no choices: {data}")
        return _coerce_message_content(choices[0]["message"]["content"]).strip()

    def _format_evidence(self, retrieved_chunks: list[RetrievedChunk]) -> str:
        if not retrieved_chunks:
            return "No evidence retrieved."

        lines: list[str] = []
        for item in retrieved_chunks:
            page = item.chunk.page_number if item.chunk.page_number is not None else "n/a"
            lines.append(
                f"[Source: {item.chunk.source_file} | Page: {page} | Chunk: {item.chunk.chunk_index}] "
                f"{item.chunk.text}"
            )
        return "\n\n".join(lines)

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
    raise ValueError("Generated answer was not text.")
