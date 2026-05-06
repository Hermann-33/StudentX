"""Small reusable CLI logging helpers."""

from __future__ import annotations


class CliLogger:
    """Plain terminal logger for grouped, human-friendly status output."""

    def __init__(self, total_steps: int) -> None:
        self.total_steps = total_steps
        self.current_step = 0

    def step(self, title: str) -> None:
        """Print a numbered pipeline step heading."""

        self.current_step += 1
        print(f"\n[{self.current_step}/{self.total_steps}] {title}")

    def bullet(self, message: str, indent: int = 0) -> None:
        """Print an indented bullet message."""

        prefix = "  " * indent
        print(f"{prefix}* {message}")

    def info(self, message: str, indent: int = 0) -> None:
        """Print an indented informational message."""

        prefix = "  " * indent
        print(f"{prefix}{message}")

    def warning(self, message: str, indent: int = 0) -> None:
        """Print an indented warning message."""

        prefix = "  " * indent
        print(f"{prefix}Warning: {message}")
