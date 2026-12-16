
import json
from pathlib import Path

from app.services.embedding import generate_embeddings
from app.services.vector_store import (
    create_vector_store,
    add_to_vector_store,
    get_indexed_chunks,
)


BASE_DIR = Path(__file__).resolve().parents[2]
CHUNKS_DIR = BASE_DIR / "chunks"


def load_document_chunks(path):
    """Load and validate chunks belonging to one document."""

    with open(path, "r", encoding="utf-8") as file:
        chunks = json.load(file)

    if not isinstance(chunks, list):
        raise ValueError(f"Invalid chunks format: {path.name}")

    if not chunks:
        raise ValueError(f"No chunks found: {path.name}")

    document_id = path.stem

    for chunk in chunks:

        if not isinstance(chunk, dict):
            raise ValueError(
                f"Invalid chunk in {path.name}"
            )

        text = chunk.get("text")

        if not isinstance(text, str) or not text.strip():
            raise ValueError(
                f"Empty or invalid text in {path.name}"
            )

        # Associate every chunk with its source document.
        chunk["document_id"] = document_id

    return chunks


def index_documents(document_id):
    """Index only a newly uploaded document."""

    if not isinstance(document_id, str) or not document_id.strip():
        raise ValueError("Invalid document ID.")

    path = CHUNKS_DIR / f"{document_id}.json"

    if not path.exists():
        raise FileNotFoundError(
            f"Chunks file not found: {path.name}"
        )

    chunks = load_document_chunks(path)

    existing_chunks = get_indexed_chunks()

    existing_ids = {
        chunk.get("document_id")
        for chunk in existing_chunks
        if isinstance(chunk, dict)
    }

    if document_id in existing_ids:
        print(f"Document already indexed: {document_id}")
        return 0

    print(
        f"Indexing document {document_id}: "
        f"{len(chunks)} chunks"
    )

    embeddings = generate_embeddings(
        [chunk["text"] for chunk in chunks]
    )

    add_to_vector_store(
        chunks,
        embeddings
    )

    print("Document indexed successfully.")

    return len(chunks)


def index_all_documents():
    """
    Discover all document chunk files and index only
    documents that are not already present in FAISS.

    Existing indexed documents are preserved.
    """

    if not CHUNKS_DIR.exists():
        raise FileNotFoundError(
            f"Chunks directory not found: {CHUNKS_DIR}"
        )

    chunk_files = sorted(
        CHUNKS_DIR.glob("*.json")
    )

    if not chunk_files:
        print("No document chunk files found.")
        return 0

    existing_chunks = get_indexed_chunks()

    existing_ids = {
        chunk.get("document_id")
        for chunk in existing_chunks
        if isinstance(chunk, dict)
    }

    new_chunks = []
    skipped_documents = 0

    for path in chunk_files:

        document_id = path.stem

        if document_id in existing_ids:
            print(f"Already indexed: {path.name}")
            skipped_documents += 1
            continue

        chunks = load_document_chunks(path)

        new_chunks.extend(chunks)

        print(
            f"Discovered: {path.name} "
            f"({len(chunks)} chunks)"
        )

    if not new_chunks:
        print("\nAll available documents are already indexed.")
        return 0

    print(
        f"\nNew documents' chunks: {len(new_chunks)}"
    )

    embeddings = generate_embeddings(
        [chunk["text"] for chunk in new_chunks]
    )

    add_to_vector_store(
        new_chunks,
        embeddings
    )

    print("\nAll new documents indexed successfully.")
    print(f"New chunks indexed: {len(new_chunks)}")
    print(f"Previously indexed documents skipped: {skipped_documents}")

    return len(new_chunks)


def rebuild_index(confirm=False):
    """
    Completely rebuild FAISS using every available chunk file.

    This replaces the existing vector index.
    Explicit confirmation is required.
    """

    if confirm is not True:
        raise RuntimeError(
            "Index rebuilding can replace existing data. "
            "Call rebuild_index(confirm=True) only after "
            "creating and verifying a backup."
        )

    if not CHUNKS_DIR.exists():
        raise FileNotFoundError(
            f"Chunks directory not found: {CHUNKS_DIR}"
        )

    chunk_files = sorted(
        CHUNKS_DIR.glob("*.json")
    )

    if not chunk_files:
        raise ValueError(
            "No document chunk files found."
        )

    all_chunks = []

    for path in chunk_files:

        chunks = load_document_chunks(path)

        all_chunks.extend(chunks)

        print(
            f"Accepted: {path.name} "
            f"({len(chunks)} chunks)"
        )

    print(f"\nTotal chunks: {len(all_chunks)}")

    embeddings = generate_embeddings(
        [chunk["text"] for chunk in all_chunks]
    )

    print("Creating new FAISS index...")

    create_vector_store(
        all_chunks,
        embeddings
    )

    print("Index rebuilt successfully.")


if __name__ == "__main__":
    print(
        "Indexing service loaded. "
        "Use index_all_documents() to add missing documents."
    )
