"""Local standard-library browser UI for StudentX."""

from __future__ import annotations

import html
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import StringIO
from pathlib import Path

from cli_logger import CliLogger
from config import AppConfig
from pipeline import run_check, run_generation
from utils import list_supported_files


class RecordingLogger(CliLogger):
    """Logger that records pipeline output for the browser UI."""

    def __init__(self, total_steps: int) -> None:
        super().__init__(total_steps)
        self._buffer = StringIO()

    def step(self, title: str) -> None:
        self.current_step += 1
        self._buffer.write(f"\n[{self.current_step}/{self.total_steps}] {title}\n")

    def bullet(self, message: str, indent: int = 0) -> None:
        self._buffer.write(f"{'  ' * indent}* {message}\n")

    def info(self, message: str, indent: int = 0) -> None:
        self._buffer.write(f"{'  ' * indent}{message}\n")

    def warning(self, message: str, indent: int = 0) -> None:
        self._buffer.write(f"{'  ' * indent}Warning: {message}\n")

    def text(self) -> str:
        return self._buffer.getvalue().strip()


class UiState:
    """Small in-memory state store for the local UI."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.last_output = "No action has been run yet."
        self.last_status = "Idle"

    def set_result(self, status: str, output: str) -> None:
        with self.lock:
            self.last_status = status
            self.last_output = output

    def snapshot(self) -> tuple[str, str]:
        with self.lock:
            return self.last_status, self.last_output


def run_ui(config: AppConfig, host: str = "127.0.0.1", port: int = 8765) -> None:
    """Start a local browser UI for checks and generation."""

    state = UiState()
    handler = _make_handler(config, state)
    server = ThreadingHTTPServer((host, port), handler)
    url = f"http://{host}:{port}"
    print(f"StudentX UI running at {url}")
    webbrowser.open(url)
    server.serve_forever()


def _make_handler(config: AppConfig, state: UiState):
    class StudentXHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path == "/":
                self._send_html(_render_home(config, state))
                return
            self.send_error(404)

        def do_POST(self) -> None:
            if self.path == "/check":
                self._run_check()
                return
            if self.path == "/run":
                self._run_generation()
                return
            self.send_error(404)

        def log_message(self, format: str, *args) -> None:
            return

        def _send_html(self, body: str) -> None:
            encoded = body.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def _redirect_home(self) -> None:
            self.send_response(303)
            self.send_header("Location", "/")
            self.end_headers()

        def _run_check(self) -> None:
            logger = RecordingLogger(total_steps=4)
            try:
                result = run_check(config, logger)
                status = "Check passed" if result.ok else "Check needs attention"
                state.set_result(status, logger.text())
            except Exception as exc:
                state.set_result("Check failed", f"Error: {exc}")
            self._redirect_home()

        def _run_generation(self) -> None:
            logger = RecordingLogger(total_steps=8)
            try:
                result = run_generation(config, logger)
                output = (
                    f"{logger.text()}\n\n"
                    f"Saved Word document: {result.docx_path}\n"
                    f"Saved AI comment report: {result.comment_report_path}"
                )
                state.set_result("Generation complete", output)
            except Exception as exc:
                state.set_result("Generation failed", f"{logger.text()}\n\nError: {exc}".strip())
            self._redirect_home()

    return StudentXHandler


def _render_home(config: AppConfig, state: UiState) -> str:
    status, output = state.snapshot()
    assignment_files = _safe_file_names(config.assignment_dir)
    source_files = _safe_file_names(config.sources_dir)
    answer_files = _visible_answer_files(config.answers_dir)
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>StudentX</title>
  <style>
    body {{ margin: 0; font-family: Georgia, 'Times New Roman', serif; background: #f6f4ef; color: #1f2933; }}
    main {{ max-width: 1080px; margin: 0 auto; padding: 32px 20px; }}
    h1 {{ margin: 0 0 4px; font-size: 34px; }}
    h2 {{ font-size: 18px; margin: 0 0 12px; }}
    .top {{ display: flex; justify-content: space-between; gap: 18px; align-items: flex-end; margin-bottom: 24px; }}
    .actions {{ display: flex; gap: 10px; flex-wrap: wrap; }}
    button {{ border: 1px solid #263238; background: #263238; color: white; padding: 10px 14px; cursor: pointer; font-size: 14px; }}
    button.secondary {{ background: transparent; color: #263238; }}
    .grid {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px; margin-bottom: 14px; }}
    section {{ background: white; border: 1px solid #ded8ca; padding: 16px; }}
    ul {{ margin: 0; padding-left: 18px; }}
    li {{ margin-bottom: 6px; overflow-wrap: anywhere; }}
    pre {{ white-space: pre-wrap; background: #101820; color: #edf2f4; padding: 16px; overflow: auto; min-height: 260px; }}
    .muted {{ color: #667085; }}
    @media (max-width: 780px) {{ .top, .grid {{ display: block; }} section {{ margin-bottom: 14px; }} }}
  </style>
</head>
<body>
  <main>
    <div class="top">
      <div>
        <h1>StudentX</h1>
        <div class="muted">Local assignment generator</div>
      </div>
      <div class="actions">
        <form method="post" action="/check"><button class="secondary" type="submit">Run Check</button></form>
        <form method="post" action="/run"><button type="submit">Generate Assignment</button></form>
      </div>
    </div>

    <div class="grid">
      {_render_file_panel("Assignment", assignment_files)}
      {_render_file_panel("Sources", source_files)}
      {_render_file_panel("Answers", answer_files)}
    </div>

    <section>
      <h2>Status: {html.escape(status)}</h2>
      <pre>{html.escape(output)}</pre>
    </section>
  </main>
</body>
</html>"""


def _render_file_panel(title: str, files: list[str]) -> str:
    if files:
        items = "".join(f"<li>{html.escape(name)}</li>" for name in files)
    else:
        items = "<li class=\"muted\">No files found</li>"
    return f"<section><h2>{html.escape(title)}</h2><ul>{items}</ul></section>"


def _safe_file_names(folder: Path) -> list[str]:
    try:
        return [path.name for path in list_supported_files(folder)]
    except Exception:
        return []


def _visible_answer_files(folder: Path) -> list[str]:
    if not folder.exists():
        return []
    return [
        path.name
        for path in sorted(folder.iterdir(), key=lambda item: item.stat().st_mtime, reverse=True)
        if path.is_file() and path.name != ".gitkeep"
    ][:10]
