"""CLI entrypoint for assignment answer generation."""

from __future__ import annotations

import sys

from assignment_analyzer import AssignmentAnalyzer
from chunker import chunk_documents
from cli_logger import CliLogger
from config import load_config
from docx_writer import write_docx
from embeddings import EmbeddingClient
from extractors import extract_document
from formatter import build_sections
from generator import AnswerGenerator
from humanizer import Humanizer
from postprocessor import validate_generated_text
from retriever import build_index, search_index
from reviewer import build_comment_report, detect_special_requirements, review_question
from utils import (
    QuestionAnswer,
    build_output_paths,
    ensure_directories,
    list_supported_files,
)


def main() -> int:
    """Run the full CLI workflow."""

    try:
        config = load_config()
        logger = CliLogger(total_steps=8)

        logger.step("Setup")
        ensure_directories(
            [config.assignment_dir, config.sources_dir, config.answers_dir]
        )
        logger.bullet(f"Project folder: {config.project_root}")
        logger.bullet("Required folders are ready: assignment/, sources/, answers/")

        logger.step("Assignment extraction")
        logger.bullet("Scanning assignment folder...")
        assignment_files = list_supported_files(config.assignment_dir)
        if not assignment_files:
            raise ValueError("No supported files found in assignment/.")
        logger.bullet(f"Found {len(assignment_files)} assignment file(s)")
        assignment_docs = []
        for path in assignment_files:
            logger.bullet(f"Extracting text from assignment file: {path.name}")
            document = extract_document(path)
            logger.bullet(f"Parsed {len(document.segments)} text segment(s) from {path.name}", indent=1)
            assignment_docs.append(document)

        logger.step("Source extraction")
        logger.bullet("Scanning source folder...")
        source_files = list_supported_files(config.sources_dir)
        if not source_files:
            raise ValueError("No supported files found in sources/.")
        logger.bullet(f"Found {len(source_files)} source file(s)")
        source_docs = []
        for path in source_files:
            logger.bullet(f"Extracting text from source file: {path.name}")
            document = extract_document(path)
            logger.bullet(f"Parsed {len(document.segments)} text segment(s) from {path.name}", indent=1)
            source_docs.append(document)
        logger.bullet(
            f"Extracted {sum(len(document.segments) for document in source_docs)} total source text segment(s)"
        )

        logger.step("Requirement analysis")
        logger.bullet("Combining assignment text for requirement analysis...")
        logger.bullet("Sending assignment brief to model for structured requirement extraction...")
        logger.bullet("Model is identifying:", indent=0)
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
        _print_requirement_summary(logger, spec)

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
        logger.bullet(f"Generating embeddings for {len(chunks)} chunk(s)...")
        chunk_embeddings = embedding_client.embed_texts([chunk.text for chunk in chunks])
        logger.bullet("Building FAISS index...")
        retrieval_index = build_index(chunks, chunk_embeddings)
        logger.bullet("FAISS index ready")

        logger.step("Answer generation")
        generator = AnswerGenerator(config)
        humanizer = Humanizer(config)
        answers: list[QuestionAnswer] = []
        reviews = []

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
            reviews.append(review)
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
        reviews = [
            review_question(answer, index)
            for index, answer in enumerate(answers, start=1)
        ]
        build_comment_report(output_log, spec, reviews)

        logger.step("Done")
        logger.bullet(f"Saved Word document: {output_docx}")
        logger.bullet(f"Saved AI comment report: {output_log}")
        return 0
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


def _print_requirement_summary(logger: CliLogger, spec) -> None:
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


if __name__ == "__main__":
    raise SystemExit(main())
