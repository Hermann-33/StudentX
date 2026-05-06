"""Embedding provider abstractions and OpenRouter implementation."""

from __future__ import annotations

import time
from typing import Any

import requests

from config import AppConfig


class EmbeddingClient:
    """Thin client for embedding generation."""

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

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Generate embeddings for texts using configured batches."""

        if not texts:
            return []

        vectors: list[list[float]] = []
        batch_size = self.config.embedding_batch_size
        for start in range(0, len(texts), batch_size):
            batch = texts[start : start + batch_size]
            vectors.extend(self._embed_batch(batch))

        return vectors

    def _embed_batch(self, texts: list[str]) -> list[list[float]]:
        """Generate embeddings for one provider request batch."""

        payload: dict[str, Any] = {
            "model": self.config.openrouter_embedding_model,
            "input": texts,
        }
        response = self._post_with_retries(payload)
        _raise_for_status(response)
        data = response.json()
        items = data.get("data")
        if not isinstance(items, list):
            raise ValueError("Embedding response is missing data list.")

        vectors = [item.get("embedding") for item in items]
        if not all(isinstance(vector, list) for vector in vectors):
            raise ValueError("Embedding response contains invalid vectors.")
        if len(vectors) != len(texts):
            raise ValueError(
                "Embedding response count did not match request count. "
                "Check whether OPENROUTER_EMBEDDING_MODEL supports the /embeddings endpoint."
            )

        return vectors

    def _post_with_retries(self, payload: dict[str, Any]) -> requests.Response:
        wait_seconds = 5
        max_attempts = 5
        last_response: requests.Response | None = None

        for attempt in range(max_attempts):
            try:
                response = self.session.post(
                    f"{self.config.openrouter_base_url}/embeddings",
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
            raise RuntimeError("Embedding request could not be sent.")
        return last_response


def _raise_for_status(response: requests.Response) -> None:
    try:
        response.raise_for_status()
    except requests.HTTPError as exc:
        message = response.text[:500]
        raise RuntimeError(f"OpenRouter request failed: {message}") from exc
