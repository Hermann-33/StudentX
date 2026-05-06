"""Source document chunking logic."""

from __future__ import annotations

from utils import ExtractedDocument, SourceChunk


def chunk_documents(
    documents: list[ExtractedDocument], chunk_size: int, chunk_overlap: int
) -> list[SourceChunk]:
    """Split extracted documents into retrieval-friendly chunks."""

    chunks: list[SourceChunk] = []

    for document in documents:
        chunk_counter = 0
        for segment in document.segments:
            segment_text = segment.text.strip()
            if not segment_text:
                continue

            start = 0
            while start < len(segment_text):
                end = min(len(segment_text), start + chunk_size)
                chunk_text = segment_text[start:end].strip()
                if chunk_text:
                    chunks.append(
                        SourceChunk(
                            chunk_id=f"{document.file_name}::chunk_{chunk_counter}",
                            text=chunk_text,
                            source_file=document.file_name,
                            page_number=segment.page_number,
                            chunk_index=chunk_counter,
                        )
                    )
                    chunk_counter += 1

                if end >= len(segment_text):
                    break
                start = max(end - chunk_overlap, start + 1)

    return chunks
