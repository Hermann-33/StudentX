"""Embedding client tests with a fake provider response."""

from __future__ import annotations

import unittest

from config import AppConfig
from embeddings import EmbeddingClient


class _FakeResponse:
    status_code = 200

    def __init__(self, count: int) -> None:
        self.count = count

    def raise_for_status(self) -> None:
        return None

    def json(self):
        return {"data": [{"embedding": [float(index), 0.0]} for index in range(self.count)]}


class _FakeSession:
    def __init__(self) -> None:
        self.headers = {}
        self.batch_sizes: list[int] = []

    def post(self, url, json, timeout):
        self.batch_sizes.append(len(json["input"]))
        return _FakeResponse(len(json["input"]))


class EmbeddingTests(unittest.TestCase):
    def test_embed_texts_batches_requests(self) -> None:
        config = AppConfig(
            project_root=__import__("pathlib").Path("."),
            assignment_dir=__import__("pathlib").Path("assignment"),
            sources_dir=__import__("pathlib").Path("sources"),
            answers_dir=__import__("pathlib").Path("answers"),
            openrouter_api_key="key",
            openrouter_base_url="https://example.test",
            openrouter_chat_model="chat",
            openrouter_embedding_model="embedding",
            enable_humanizer=False,
            humanizer_model="chat",
            humanizer_max_chars=12000,
            embedding_batch_size=2,
            top_k=5,
            chunk_size=1200,
            chunk_overlap=200,
        )
        client = EmbeddingClient(config)
        fake_session = _FakeSession()
        client.session = fake_session

        vectors = client.embed_texts(["a", "b", "c", "d", "e"])

        self.assertEqual(len(vectors), 5)
        self.assertEqual(fake_session.batch_sizes, [2, 2, 1])


if __name__ == "__main__":
    unittest.main()
