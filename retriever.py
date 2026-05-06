"""FAISS-backed retrieval for source chunks."""

from __future__ import annotations

from dataclasses import dataclass

import faiss
import numpy as np

from utils import RetrievedChunk, SourceChunk


@dataclass(slots=True)
class RetrievalIndex:
    """In-memory FAISS index with chunk metadata."""

    index: faiss.IndexFlatL2
    chunks: list[SourceChunk]
    vectors: np.ndarray


def build_index(chunks: list[SourceChunk], embeddings: list[list[float]]) -> RetrievalIndex:
    """Create a simple exact FAISS index."""

    if not chunks:
        raise ValueError("No source chunks available to index.")
    if len(chunks) != len(embeddings):
        raise ValueError("Chunk count and embedding count do not match.")

    matrix = np.array(embeddings, dtype="float32")
    if matrix.ndim != 2 or matrix.shape[0] != len(chunks) or matrix.shape[1] == 0:
        raise ValueError("Embeddings must be non-empty vectors with consistent dimensions.")
    dimension = matrix.shape[1]
    index = faiss.IndexFlatL2(dimension)
    index.add(matrix)
    return RetrievalIndex(index=index, chunks=chunks, vectors=matrix)


def search_index(
    retrieval_index: RetrievalIndex,
    query_embedding: list[float],
    top_k: int,
) -> list[RetrievedChunk]:
    """Search for the most similar chunks."""

    query = np.array([query_embedding], dtype="float32")
    distances, indices = retrieval_index.index.search(query, top_k)
    results: list[RetrievedChunk] = []

    for score, idx in zip(distances[0], indices[0], strict=False):
        if idx < 0:
            continue
        results.append(
            RetrievedChunk(
                chunk=retrieval_index.chunks[idx],
                score=float(score),
            )
        )

    return results
