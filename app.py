"""CLI entrypoint for StudentX."""

from __future__ import annotations

import argparse
import sys

from cli_logger import CliLogger
from config import load_config
from pipeline import run_check, run_generation
from ui_server import run_ui


def main() -> int:
    """Dispatch CLI, check, and local UI modes."""

    parser = argparse.ArgumentParser(
        description="Generate assignment answers from local assignment/ and sources/ files."
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Validate local setup without API calls or output writes.",
    )
    parser.add_argument(
        "--ui",
        action="store_true",
        help="Start the local browser UI.",
    )
    args = parser.parse_args()

    try:
        config = load_config()
        if args.check:
            result = run_check(config, CliLogger(total_steps=4))
            return 0 if result.ok else 1
        if args.ui:
            run_ui(config)
            return 0

        run_generation(config, CliLogger(total_steps=8))
        return 0
    except KeyboardInterrupt:
        print("Interrupted.", file=sys.stderr)
        return 130
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
