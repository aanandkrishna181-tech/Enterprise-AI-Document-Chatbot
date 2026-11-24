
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

KEEP_DOCUMENT_IDS = {
    "0e771ff4c1ce4796b63878896993d6cd",
    "39745d80168e4c4ab06e7347241a6bb0",
    "4291ca7a85834d28bcf55625a5397246",
}


def rebuild_index():
    """Rebuild the index using only the selected documents."""

    all_chunks = []

    for document_id in KEEP_DOCUMENT_IDS:
        path = CHUNKS_DIR / f"{document_id}.json"

        if not path.exists():
            raise FileNotFoundError(f"Missing file: {path.name}")

        with open(path, "r", encoding="utf-8") as file:
            chunks = json.load(file)

        if not isinstance(chunks, list) or not chunks:
            raise ValueError(f"Invalid chunks: {path.name}")

        for chunk in chunks:
            if not isinstance(chunk, dict):
                raise ValueError(f"Invalid chunk in {path.name}")

            if not chunk.get("text", "").strip():
                raise ValueError(f"Empty text in {path.name}")

            if (
                not isinstance(chunk.get("page"), int)
                or chunk["page"] < 1
            ):
                raise ValueError(f"Missing page number in {path.name}")

            chunk["document_id"] = document_id
            all_chunks.append(chunk)

        print(f"Accepted: {path.name} - {len(chunks)} chunks")

    print(f"\nTotal chunks: {len(all_chunks)}")

    embeddings = generate_embeddings(
        [chunk["text"] for chunk in all_chunks]
    )

    print("Creating clean FAISS index...")
    create_vector_store(all_chunks, embeddings)

    print("Clean index created successfully!")


def index_documents(document_id):
    """Index only the newly uploaded document."""

    path = CHUNKS_DIR / f"{document_id}.json"

    if not path.exists():
        raise FileNotFoundError(f"Chunks file not found: {path.name}")

    with open(path, "r", encoding="utf-8") as file:
        chunks = json.load(file)

    if not isinstance(chunks, list):
        raise ValueError("Invalid chunks format.")

    if not chunks:
        return 0

    for chunk in chunks:
        if not isinstance(chunk, dict):
            raise ValueError("Invalid chunk format.")

        if not chunk.get("text", "").strip():
            raise ValueError("Document contains an empty chunk.")

        chunk["document_id"] = document_id

    existing_chunks = get_indexed_chunks()

    existing_ids = {
        chunk.get("document_id")
        for chunk in existing_chunks
    }

    if document_id in existing_ids:
        print(f"Document already indexed: {document_id}")
        return len(chunks)

    print(f"Indexing new document: {len(chunks)} chunks")

    embeddings = generate_embeddings(
        [chunk["text"] for chunk in chunks]
    )

    add_to_vector_store(chunks, embeddings)

    print("New document indexed successfully!")

    return len(chunks)


if __name__ == "__main__":
    rebuild_index()
