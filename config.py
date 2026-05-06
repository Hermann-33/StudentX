"""Application configuration and shared settings."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


DEFAULT_FONT_NAME = "Times New Roman"
DEFAULT_FONT_SIZE = 12
DEFAULT_LINE_SPACING = 1.5
DEFAULT_ALIGNMENT = "justify"
DEFAULT_PAGE_SIZE = "A4"
DEFAULT_CITATION_STYLE = "unspecified"


@dataclass(slots=True)
class AppConfig:
    """Runtime configuration loaded from environment variables."""

    project_root: Path
    assignment_dir: Path
    sources_dir: Path
    answers_dir: Path
    openrouter_api_key: str
    openrouter_base_url: str
    openrouter_chat_model: str
    openrouter_embedding_model: str
    enable_humanizer: bool
    humanizer_model: str
    humanizer_max_chars: int
    embedding_batch_size: int
    top_k: int
    chunk_size: int
    chunk_overlap: int
    request_timeout_seconds: int = 90


def load_config() -> AppConfig:
    """Load and validate application configuration."""

    load_dotenv()

    project_root = Path(__file__).resolve().parent
    assignment_dir = project_root / "assignment"
    sources_dir = project_root / "sources"
    answers_dir = project_root / "answers"

    openrouter_api_key = os.getenv("OPENROUTER_API_KEY", "").strip()
    openrouter_base_url = (
        os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1").strip()
    )
    openrouter_chat_model = os.getenv("OPENROUTER_CHAT_MODEL", "").strip()
    openrouter_embedding_model = os.getenv("OPENROUTER_EMBEDDING_MODEL", "").strip()
    enable_humanizer = _read_bool("ENABLE_HUMANIZER", False)
    humanizer_model = os.getenv("HUMANIZER_MODEL", "").strip()
    humanizer_max_chars = _read_int("HUMANIZER_MAX_CHARS", 12000)
    embedding_batch_size = _read_int("EMBEDDING_BATCH_SIZE", 32)
    top_k = _read_int("TOP_K", 5)
    chunk_size = _read_int("CHUNK_SIZE", 1200)
    chunk_overlap = _read_int("CHUNK_OVERLAP", 200)

    if not openrouter_api_key:
        raise ValueError("Missing OPENROUTER_API_KEY in environment.")
    if not openrouter_chat_model:
        raise ValueError("Missing OPENROUTER_CHAT_MODEL in environment.")
    if not openrouter_embedding_model:
        raise ValueError("Missing OPENROUTER_EMBEDDING_MODEL in environment.")
    if chunk_overlap >= chunk_size:
        raise ValueError("CHUNK_OVERLAP must be smaller than CHUNK_SIZE.")
    if humanizer_max_chars <= 0:
        raise ValueError("HUMANIZER_MAX_CHARS must be greater than zero.")
    if embedding_batch_size <= 0:
        raise ValueError("EMBEDDING_BATCH_SIZE must be greater than zero.")
    if not humanizer_model:
        humanizer_model = openrouter_chat_model

    return AppConfig(
        project_root=project_root,
        assignment_dir=assignment_dir,
        sources_dir=sources_dir,
        answers_dir=answers_dir,
        openrouter_api_key=openrouter_api_key,
        openrouter_base_url=openrouter_base_url.rstrip("/"),
        openrouter_chat_model=openrouter_chat_model,
        openrouter_embedding_model=openrouter_embedding_model,
        enable_humanizer=enable_humanizer,
        humanizer_model=humanizer_model,
        humanizer_max_chars=humanizer_max_chars,
        embedding_batch_size=embedding_batch_size,
        top_k=top_k,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )


def _read_int(name: str, default: int) -> int:
    raw_value = os.getenv(name, str(default)).strip()
    try:
        return int(raw_value)
    except ValueError as exc:
        raise ValueError(f"Environment variable {name} must be an integer.") from exc


def _read_bool(name: str, default: bool) -> bool:
    raw_value = os.getenv(name, str(default)).strip().lower()
    if raw_value in {"1", "true", "yes", "y", "on"}:
        return True
    if raw_value in {"0", "false", "no", "n", "off"}:
        return False
    raise ValueError(f"Environment variable {name} must be true or false.")
