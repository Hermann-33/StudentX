"""Shared StudentX pipeline operations for CLI and local UI."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from assignment_analyzer import AssignmentAnalyzer
from chunker import chunk_documents
from cli_logger import CliLogger
from config import AppConfig
from docx_writer import write_docx
from embeddings import EmbeddingClient
from extractors import extract_document
from formatter import build_sections
from generator import AnswerGenerator
from humanizer import Humanizer
from postprocessor import validate_generated_text
from retriever import build_index, search_index
from reviewer import build_comment_report, detect_special_requirements, review_question
from utils import QuestionAnswer, build_output_paths, ensure_directories, list_supported_files


@dataclass(slots=True)
class PipelineResult:
    """Generated output paths from a successful run."""

    docx_path: Path
    comment_report_path: Path


@dataclass(slots=True)
class CheckResult:
    """No-network readiness check results."""

    ok: bool
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def run_generation(config: AppConfig, logger: CliLogger | None = None) -> PipelineResult:
    """Run the full generation pipeline."""

    logger = logger or CliLogger(total_steps=8)

    logger.step("Setup")
    ensure_directories([config.assignment_dir, config.sources_dir, config.answers_dir])
    logger.bullet(f"Project folder: {config.project_root}")
    logger.bullet("Required folders are ready: assignment/, sources/, answers/")

    logger.step("Assignment extraction")
    assignment_docs = _extract_folder_documents(
        logger=logger,
        folder=config.assignment_dir,
        label="assignment",
    )

    logger.step("Source extraction")
    source_docs = _extract_folder_documents(
        logger=logger,
        folder=config.sources_dir,
        label="source",
    )
    logger.bullet(
        f"Extracted {sum(len(document.segments) for document in source_docs)} total source text segment(s)"
    )

    logger.step("Requirement analysis")
    logger.bullet("Combining assignment text for requirement analysis...")
    logger.bullet("Sending assignment brief to model for structured requirement extraction...")
    logger.bullet("Model is identifying:")
    for item in [
        "assignment title",
        "questions/tasks",
        "formatting requirements",
        "citation style",
        "word count instructions",
        "document structure",
    ]:
        logger.bullet(item, indent=1)
    analyzer = AssignmentAnalyzer(config)
    spec = analyzer.analyze(assignment_docs)
    logger.bullet("Requirement extraction complete")
    print_requirement_summary(logger, spec)

    logger.step("Retrieval preparation")
    logger.bullet("Building source chunks...")
    chunks = chunk_documents(
        source_docs,
        chunk_size=config.chunk_size,
        chunk_overlap=config.chunk_overlap,
    )
    if not chunks:
        raise ValueError("No source text could be chunked from sources/.")
    logger.bullet(f"Built {len(chunks)} retrieval chunk(s)")

    embedding_client = EmbeddingClient(config)
    logger.bullet(
        f"Generating embeddings for {len(chunks)} chunk(s) in batches of {config.embedding_batch_size}..."
    )
    chunk_embeddings = embedding_client.embed_texts([chunk.text for chunk in chunks])
    logger.bullet("Building FAISS index...")
    retrieval_index = build_index(chunks, chunk_embeddings)
    logger.bullet("FAISS index ready")

    logger.step("Answer generation")
    generator = AnswerGenerator(config)
    humanizer = Humanizer(config)
    answers: list[QuestionAnswer] = []

    for index, question in enumerate(spec.questions, start=1):
        logger.bullet(f"Retrieving evidence for Question {index}...")
        query_embedding = embedding_client.embed_texts([question.prompt])[0]
        retrieved = search_index(retrieval_index, query_embedding, config.top_k)
        logger.bullet(f"Retrieved {len(retrieved)} evidence chunk(s) for Question {index}", indent=1)
        warnings: list[str] = []
        if not retrieved:
            warnings.append("No supporting evidence was retrieved.")
            logger.warning(f"No supporting evidence was retrieved for Question {index}", indent=1)

        logger.bullet(f"Generating answer for Question {index}...")
        answer_text = generator.generate_answer(spec, question, retrieved)
        logger.bullet(f"Cleaning generated answer for Question {index}...")
        validation = validate_generated_text(answer_text, question=question)
        answer_text = validation.cleaned_text
        if validation.issues:
            warnings.extend(
                [f"Validation cleaned output issue: {issue}" for issue in validation.issues]
            )
            logger.warning(
                f"Cleaned lingering output issues for Question {index}: {', '.join(validation.issues)}",
                indent=1,
            )

        if config.enable_humanizer:
            logger.bullet(f"Humanizing answer for Question {index}...")
        else:
            logger.bullet("Humanizer disabled, skipping")
        humanized = humanizer.humanize_answer(spec, question, answer_text)
        answer_text = humanized.text
        if humanized.skipped:
            logger.warning(humanized.reason, indent=1)
            warnings.append(humanized.reason)
        else:
            logger.bullet("Humanization complete", indent=1)

        logger.bullet(f"Validating final answer for Question {index}...")
        final_validation = validate_generated_text(answer_text, question=question)
        answer_text = final_validation.cleaned_text
        if final_validation.issues:
            warnings.extend(
                [f"Final validation found output issue: {issue}" for issue in final_validation.issues]
            )
            logger.warning(
                f"Final validation found output issues for Question {index}: {', '.join(final_validation.issues)}",
                indent=1,
            )

        question_answer = QuestionAnswer(
            question=question,
            answer_text=answer_text,
            retrieved_chunks=retrieved,
            warnings=warnings,
        )
        answers.append(question_answer)
        review = review_question(question_answer, index)
        logger.bullet(
            f"Review for Question {index}: {review.completion_status}; manual action required: {'yes' if review.manual_action_required else 'no'}",
            indent=1,
        )

    logger.step("Document formatting")
    logger.bullet("Building formatted document sections...")
    sections = build_sections(spec, answers)
    output_docx, output_log = build_output_paths(config.answers_dir, spec.title)
    logger.bullet("Writing final Word document...")
    write_docx(output_docx, spec, sections)

    logger.step("AI comment report")
    logger.bullet("Writing AI comment report...")
    reviews = [review_question(answer, index) for index, answer in enumerate(answers, start=1)]
    build_comment_report(output_log, spec, reviews)

    logger.step("Done")
    logger.bullet(f"Saved Word document: {output_docx}")
    logger.bullet(f"Saved AI comment report: {output_log}")
    return PipelineResult(docx_path=output_docx, comment_report_path=output_log)


def run_check(config: AppConfig, logger: CliLogger | None = None) -> CheckResult:
    """Validate local setup without API calls or output writes."""

    logger = logger or CliLogger(total_steps=4)
    warnings: list[str] = []
    errors: list[str] = []

    logger.step("Configuration")
    logger.bullet(f"Project folder: {config.project_root}")
    logger.bullet(f"Chat model: {config.openrouter_chat_model}")
    logger.bullet(f"Embedding model: {config.openrouter_embedding_model}")
    logger.bullet(f"Humanizer enabled: {'yes' if config.enable_humanizer else 'no'}")
    logger.bullet(f"Embedding batch size: {config.embedding_batch_size}")
    if config.enable_humanizer:
        warnings.append("Humanizer is enabled and will make extra chat-model calls during full runs.")
        logger.warning(warnings[-1])

    logger.step("Folders")
    ensure_directories([config.assignment_dir, config.sources_dir, config.answers_dir])
    for folder in [config.assignment_dir, config.sources_dir, config.answers_dir]:
        logger.bullet(f"Folder ready: {folder}")

    logger.step("Input files")
    assignment_docs = _check_folder(
        logger=logger,
        folder=config.assignment_dir,
        label="assignment",
        errors=errors,
        warnings=warnings,
    )
    source_docs = _check_folder(
        logger=logger,
        folder=config.sources_dir,
        label="source",
        errors=errors,
        warnings=warnings,
    )

    logger.step("Local pipeline readiness")
    if source_docs:
        chunks = chunk_documents(
            source_docs,
            chunk_size=config.chunk_size,
            chunk_overlap=config.chunk_overlap,
        )
        logger.bullet(f"Chunking check: {len(chunks)} source chunk(s) would be created")
        if not chunks:
            errors.append("Source files were found, but no text chunks could be created.")
            logger.warning(errors[-1])
    if assignment_docs:
        logger.bullet(
            f"Assignment extraction check: {sum(len(document.segments) for document in assignment_docs)} segment(s)"
        )

    _embedding_model_hint(config, warnings, logger)
    ok = not errors
    logger.bullet(f"Check result: {'ready' if ok else 'needs attention'}")
    return CheckResult(ok=ok, warnings=warnings, errors=errors)


def print_requirement_summary(logger: CliLogger, spec) -> None:
    """Print structured requirement analysis details."""

    profile = spec.format_profile
    special_requirements = detect_special_requirements(spec)
    logger.bullet(f"Assignment title: {spec.title}")
    logger.bullet(f"Questions detected: {len(spec.questions)}")
    logger.bullet(f"General instructions detected: {len(spec.instructions)}")
    logger.bullet(f"Citation style: {spec.citation_style or 'not specified'}")
    logger.bullet(f"Word count: {spec.word_count if spec.word_count is not None else 'not specified'}")
    logger.bullet(
        "Formatting profile: "
        f"{profile.font_name}, {profile.font_size_pt} pt, "
        f"{profile.line_spacing} spacing, {profile.paragraph_alignment}"
    )
    if special_requirements:
        logger.bullet("Special requirements detected:")
        for requirement in special_requirements:
            logger.bullet(requirement, indent=1)
    else:
        logger.bullet("Special requirements detected: none")

    for index, question in enumerate(spec.questions, start=1):
        question_text = " ".join([question.prompt, *question.instructions]).lower()
        if "screenshot" in question_text or "screen shot" in question_text:
            logger.warning(f"screenshot-based requirement detected in Question {index}")


def _extract_folder_documents(logger: CliLogger, folder: Path, label: str):
    logger.bullet(f"Scanning {label} folder...")
    files = list_supported_files(folder)
    if not files:
        raise ValueError(f"No supported files found in {folder.name}/.")
    logger.bullet(f"Found {len(files)} {label} file(s)")

    documents = []
    for path in files:
        logger.bullet(f"Extracting text from {label} file: {path.name}")
        document = extract_document(path)
        logger.bullet(f"Parsed {len(document.segments)} text segment(s) from {path.name}", indent=1)
        documents.append(document)
    return documents


def _check_folder(
    logger: CliLogger,
    folder: Path,
    label: str,
    errors: list[str],
    warnings: list[str],
):
    logger.bullet(f"Scanning {label} folder...")
    files = list_supported_files(folder)
    if not files:
        message = f"No supported files found in {folder.name}/."
        errors.append(message)
        logger.warning(message)
        return []

    logger.bullet(f"Found {len(files)} {label} file(s)")
    documents = []
    for path in files:
        try:
            document = extract_document(path)
            documents.append(document)
            if document.segments:
                logger.bullet(f"{path.name}: {len(document.segments)} text segment(s)", indent=1)
            else:
                message = f"{path.name} was readable but no text was extracted."
                warnings.append(message)
                logger.warning(message, indent=1)
        except Exception as exc:
            message = f"Could not extract {path.name}: {exc}"
            errors.append(message)
            logger.warning(message, indent=1)
    return documents


def _embedding_model_hint(config: AppConfig, warnings: list[str], logger: CliLogger) -> None:
    model = config.openrouter_embedding_model.lower()
    if "embedding" not in model and "embed" not in model:
        message = (
            "OPENROUTER_EMBEDDING_MODEL does not look like an embedding model. "
            "The full run may fail at the /embeddings call."
        )
        warnings.append(message)
        logger.warning(message)
