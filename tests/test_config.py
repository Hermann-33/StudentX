"""Config tests that do not call external services."""

from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from config import load_config


class ConfigTests(unittest.TestCase):
    def test_load_config_defaults_humanizer_off_and_batches_embeddings(self) -> None:
        env = {
            "OPENROUTER_API_KEY": "test-key",
            "OPENROUTER_CHAT_MODEL": "test-chat",
            "OPENROUTER_EMBEDDING_MODEL": "test-embedding",
        }
        with patch("config.load_dotenv", lambda: None), patch.dict(os.environ, env, clear=True):
            config = load_config()

        self.assertFalse(config.enable_humanizer)
        self.assertEqual(config.humanizer_model, "test-chat")
        self.assertEqual(config.embedding_batch_size, 32)


if __name__ == "__main__":
    unittest.main()
