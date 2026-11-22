
import faiss
import numpy as np
import json
from pathlib import Path


# Storage locations
BASE_DIR = Path(__file__).resolve().parents[2]
VECTOR_DIR = BASE_DIR / "vector_store"

VECTOR_DIR.mkdir(exist_ok=True)

INDEX_PATH = VECTOR_DIR / "faiss.index"
DATA_PATH = VECTOR_DIR / "chunks.json"


def create_vector_store(chunks, embeddings):
    """Create and save a new normalized FAISS vector index."""

    embeddings = np.asarray(embeddings, dtype="float32")

    if embeddings.ndim != 2 or len(embeddings) == 0:
        raise ValueError("Embeddings must be a non-empty 2D array.")

    if len(chunks) != len(embeddings):
        raise ValueError("Chunks and embeddings count must match.")

    faiss.normalize_L2(embeddings)

    dimension = embeddings.shape[1]

    index = faiss.IndexFlatIP(dimension)
    index.add(embeddings)

    faiss.write_index(index, str(INDEX_PATH))

    DATA_PATH.write_text(
        json.dumps(chunks, indent=4, ensure_ascii=False),
        encoding="utf-8"
    )

    return index


def add_to_vector_store(chunks, embeddings):
    """Add new document chunks without rebuilding the existing index."""

    embeddings = np.asarray(embeddings, dtype="float32")

    if embeddings.ndim != 2 or len(embeddings) == 0:
        raise ValueError("Embeddings must be a non-empty 2D array.")

    if len(chunks) != len(embeddings):
        raise ValueError("Chunks and embeddings count must match.")

    faiss.normalize_L2(embeddings)

    # Create a new index if no previous index exists
    if not INDEX_PATH.exists() and not DATA_PATH.exists():
        return create_vector_store(chunks, embeddings)

    # Avoid silently losing existing index data
    if not INDEX_PATH.exists() or not DATA_PATH.exists():
        raise RuntimeError(
            "FAISS index files are incomplete. "
            "Please restore both index files before continuing."
        )

    index = faiss.read_index(str(INDEX_PATH))

    stored_chunks = json.loads(
        DATA_PATH.read_text(encoding="utf-8")
    )

    if index.ntotal != len(stored_chunks):
        raise RuntimeError(
            "FAISS index and stored chunks are inconsistent."
        )

    if embeddings.shape[1] != index.d:
        raise ValueError(
            "New embedding dimension does not match the existing index."
        )

    # Add only the new embeddings
    index.add(embeddings)

    # Add the corresponding chunks in the same order
    stored_chunks.extend(chunks)

    # Save updated index and chunks
    faiss.write_index(index, str(INDEX_PATH))

    DATA_PATH.write_text(
        json.dumps(stored_chunks, indent=4, ensure_ascii=False),
        encoding="utf-8"
    )

    return index


def get_indexed_chunks():
    """Return chunks already stored in the vector database."""

    if not INDEX_PATH.exists() and not DATA_PATH.exists():
        return []

    if not INDEX_PATH.exists() or not DATA_PATH.exists():
        raise RuntimeError(
            "FAISS index files are incomplete."
        )

    index = faiss.read_index(str(INDEX_PATH))

    chunks = json.loads(
        DATA_PATH.read_text(encoding="utf-8")
    )

    if index.ntotal != len(chunks):
        raise RuntimeError(
            "FAISS index and stored chunks are inconsistent."
        )

    return chunks


def search_vector_store(query_embedding, top_k=3):
    """Search for the most relevant document chunks."""

    if not INDEX_PATH.exists() or not DATA_PATH.exists():
        raise FileNotFoundError(
            "Vector store has not been created yet."
        )

    index = faiss.read_index(str(INDEX_PATH))

    chunks = json.loads(
        DATA_PATH.read_text(encoding="utf-8")
    )

    query_embedding = np.asarray(
        query_embedding,
        dtype="float32"
    ).reshape(1, -1)

    faiss.normalize_L2(query_embedding)

    if query_embedding.shape[1] != index.d:
        raise ValueError(
            "Query embedding dimension does not match the index."
        )

    if index.ntotal != len(chunks):
        raise RuntimeError(
            "FAISS index and stored chunks are inconsistent."
        )

    search_count = min(top_k, index.ntotal)

    if search_count == 0:
        return []

    scores, indices = index.search(
        query_embedding,
        search_count
    )

    results = []

    for score, idx in zip(scores[0], indices[0]):
        if idx == -1:
            continue

        results.append({
            "score": float(score),
            "chunk": chunks[idx]
        })

    return results
