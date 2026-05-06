"""Core behavior tests for StudentX."""

from __future__ import annotations

import unittest

from chunker import chunk_documents
from postprocessor import clean_generated_text
from retriever import build_index
from reviewer import review_question
from utils import (
    AssignmentQuestion,
    ExtractedDocument,
    QuestionAnswer,
    RetrievedChunk,
    SourceChunk,
    TextSegment,
)


class CoreTests(unittest.TestCase):
    def test_chunk_documents_preserves_metadata(self) -> None:
        document = ExtractedDocument(
            path=__file__,
            file_name="notes.txt",
            file_type="txt",
            segments=[TextSegment(text="abcdefghijklmnopqrstuvwxyz", page_number=3)],
        )

        chunks = chunk_documents([document], chunk_size=10, chunk_overlap=2)

        self.assertGreater(len(chunks), 1)
        self.assertEqual(chunks[0].source_file, "notes.txt")
        self.assertEqual(chunks[0].page_number, 3)

    def test_postprocessor_preserves_required_screenshot_marker(self) -> None:
        question = AssignmentQuestion(
            question_id="Q1",
            prompt="Demonstrate a Windows command with screenshots.",
        )

        cleaned = clean_generated_text("[Insert Screenshot here]", question=question)

        self.assertEqual(cleaned, "Screenshot: To be inserted")

    def test_reviewer_marks_screenshot_action_required(self) -> None:
        question = AssignmentQuestion(
            question_id="Q3",
            prompt="Demonstrate Windows commands with screenshots.",
        )
        chunk = SourceChunk(
            chunk_id="c1",
            text="command notes",
            source_file="notes.pdf",
            page_number=1,
            chunk_index=0,
        )
        answer = (
            "The dir command lists files and folders in the current directory. "
            "Screenshot: To be inserted "
            "This should be replaced after running the command in Command Prompt. "
        ) * 3

        review = review_question(
            answer=QuestionAnswer(
                question=question,
                answer_text=answer,
                retrieved_chunks=[RetrievedChunk(chunk=chunk, score=0.4)],
            ),
            question_index=3,
        )

        self.assertTrue(review.manual_action_required)
        self.assertIn("screenshots", review.ai_comment)

    def test_retriever_rejects_empty_embedding_vectors(self) -> None:
        chunk = SourceChunk(
            chunk_id="c1",
            text="text",
            source_file="notes.txt",
            page_number=None,
            chunk_index=0,
        )

        with self.assertRaises(ValueError):
            build_index([chunk], [[]])


if __name__ == "__main__":
    unittest.main()
