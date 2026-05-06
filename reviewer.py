"""Question review and user-facing AI comment report generation."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from formatter import derive_section_heading
from utils import AssignmentQuestion, AssignmentSpec, QuestionAnswer, QuestionReview


MANUAL_REQUIREMENT_KEYWORDS = {
    "screenshot": "insert screenshots of command execution",
    "screen shot": "insert screenshots of command execution",
    "cmd": "verify command output and add screenshots if required",
    "powershell": "verify command output and add screenshots if required",
    "terminal": "verify command output and add screenshots if required",
    "reflection": "review the reflection and personalize it in your own voice",
    "reflect": "review the reflection and personalize it in your own voice",
    "personal": "review the reflection and personalize it in your own voice",
}

SPECIAL_REQUIREMENT_KEYWORDS = {
    "screenshots": ["screenshot", "screen shot"],
    "reflection": ["reflection", "reflect"],
    "comparison table": ["comparison table", "compare in a table"],
    "references section": ["references", "reference list", "bibliography"],
    "command demonstration": ["command", "cmd", "powershell", "terminal"],
}


def detect_special_requirements(spec: AssignmentSpec) -> list[str]:
    """Detect high-level assignment requirements from structured parsed data."""

    combined_parts = [
        spec.title,
        *spec.instructions,
        *spec.document_structure,
        spec.citation_style,
    ]
    for question in spec.questions:
        combined_parts.extend([question.prompt, *question.instructions])

    combined = " ".join(combined_parts).lower()
    detected: list[str] = []
    for label, keywords in SPECIAL_REQUIREMENT_KEYWORDS.items():
        if any(keyword in combined for keyword in keywords):
            detected.append(label)
    return detected


def review_question(
    answer: QuestionAnswer,
    question_index: int,
) -> QuestionReview:
    """Build a user-facing review entry for one generated question answer."""

    question = answer.question
    heading = _report_heading(question, question_index)
    answer_text = answer.answer_text.strip()
    source_count = len(answer.retrieved_chunks)
    best_score = min((item.score for item in answer.retrieved_chunks), default=None)
    manual_actions = _manual_actions_for(question, answer_text)
    substantial_answer = len(answer_text.split()) >= 80
    has_placeholder = "screenshot: to be inserted" in answer_text.lower()

    if source_count == 0:
        source_coverage = "Not supported by uploaded notes"
    elif source_count < 2 or not substantial_answer:
        source_coverage = "Partially supported by uploaded notes"
    else:
        source_coverage = "Fully supported by uploaded notes"

    if has_placeholder and source_count > 0:
        source_coverage = "Fully supported for explanations, but screenshots must be added manually"

    if source_count == 0 or not substantial_answer:
        completion_status = "Incomplete"
    elif manual_actions:
        completion_status = "Complete with manual additions needed"
    elif source_count < 2:
        completion_status = "Partially complete"
    else:
        completion_status = "Complete"

    if source_count > 0 and best_score is not None and best_score > 2.0:
        if completion_status == "Complete":
            completion_status = "Partially complete"
        if source_coverage == "Fully supported by uploaded notes":
            source_coverage = "Partially supported by uploaded notes"

    manual_action_required = bool(manual_actions)
    manual_action_instructions = _manual_instructions(manual_actions)
    ai_comment = _ai_comment(
        completion_status=completion_status,
        source_coverage=source_coverage,
        manual_actions=manual_actions,
    )

    return QuestionReview(
        question_id=question.question_id,
        heading=heading,
        completion_status=completion_status,
        source_coverage=source_coverage,
        manual_action_required=manual_action_required,
        manual_action_instructions=manual_action_instructions,
        ai_comment=ai_comment,
    )


def build_comment_report(
    output_path: Path,
    spec: AssignmentSpec,
    reviews: list[QuestionReview],
) -> None:
    """Write a readable AI comment report for the user."""

    lines: list[str] = [
        "Assignment Comment Report",
        f"Generated on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
        f"Assignment Title: {spec.title}",
        "",
    ]

    for index, review in enumerate(reviews, start=1):
        lines.extend(
            [
                f"Question {index}: {review.heading}",
                f"Status: {review.completion_status}",
                f"Source Coverage: {review.source_coverage}",
                f"Manual Action Required: {'Yes' if review.manual_action_required else 'No'}",
            ]
        )
        if review.manual_action_required:
            lines.extend(
                [
                    "Manual Action Instructions:",
                    review.manual_action_instructions,
                ]
            )
        lines.extend(
            [
                "AI Comment:",
                review.ai_comment,
                "",
                "---",
                "",
            ]
        )

    output_path.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")


def _manual_actions_for(question: AssignmentQuestion, answer_text: str) -> list[str]:
    combined = " ".join([question.prompt, *question.instructions, answer_text]).lower()
    actions: list[str] = []
    for keyword, action in MANUAL_REQUIREMENT_KEYWORDS.items():
        if keyword in combined and action not in actions:
            actions.append(action)
    if (
        "command" in combined
        and any(keyword in combined for keyword in ["demonstrate", "screenshot", "screen shot", "run each", "execute"])
        and "verify command output and add screenshots if required" not in actions
    ):
        actions.append("verify command output and add screenshots if required")
    if "screenshot: to be inserted" in combined and "insert screenshots of command execution" not in actions:
        actions.insert(0, "insert screenshots of command execution")
    return actions


def _report_heading(question: AssignmentQuestion, question_index: int) -> str:
    prompt = " ".join(question.prompt.split())
    if prompt:
        return prompt[:140] + ("..." if len(prompt) > 140 else "")
    return derive_section_heading(question.question_id, question_index)


def _manual_instructions(actions: list[str]) -> str:
    instructions: list[str] = []

    if "insert screenshots of command execution" in actions:
        instructions.append(
            "Open Command Prompt or PowerShell, run each listed command, capture a screenshot of the output, and insert it under the relevant command explanation in the Word document."
        )
        instructions.append("Replace every 'Screenshot: To be inserted' marker with your actual screenshot.")

    if "verify command output and add screenshots if required" in actions:
        instructions.append(
            "Check the command demonstration section against your assignment requirements and confirm that every required command has an explanation and screenshot."
        )

    if "review the reflection and personalize it in your own voice" in actions:
        instructions.append(
            "Read the reflection section and rewrite any sentences that do not sound like your own experience before submitting."
        )

    if not instructions:
        instructions.append("Review this answer manually before submission.")

    return " ".join(instructions)


def _ai_comment(
    completion_status: str,
    source_coverage: str,
    manual_actions: list[str],
) -> str:
    if manual_actions and any("screenshot" in action for action in manual_actions):
        return (
            "The written answer is present, but screenshots still need to be added by you before submission."
        )
    if manual_actions and any("reflection" in action for action in manual_actions):
        return (
            "The reflection answer is present, but it should be reviewed and personalized so it sounds like your own learning experience."
        )
    if completion_status == "Complete" and source_coverage == "Fully supported by uploaded notes":
        return "This answer appears complete and supported by the uploaded materials."
    if source_coverage == "Partially supported by uploaded notes":
        return (
            "The uploaded notes appear to support this answer only partially, so you should review it against any additional course materials or lecturer expectations."
        )
    if source_coverage == "Not supported by uploaded notes":
        return (
            "The uploaded notes did not provide enough relevant support for this question, so manual review and additional source material are required."
        )
    return "This answer was generated and cleaned, but it should still be reviewed before submission."
