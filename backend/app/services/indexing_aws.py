
import os

# IMPORTANT:
# Set the AWS vector directory before importing vector_store.
os.environ["VECTOR_STORE_DIR"] = "/app/vector_store_aws"

import json
from pathlib import Path

from app.services.embedding_aws import generate_embeddings
from app.services.vector_store import create_vector_store


BASE_DIR = Path(__file__).resolve().parents[2]
CHUNKS_DIR = BASE_DIR / "chunks"


def rebuild_aws_index():
    """
    Build a separate AWS FAISS index using Gemini embeddings.
    Does not use or overwrite the local Windows index.
    """

    if not CHUNKS_DIR.exists():
        raise FileNotFoundError(
            f"Chunks directory not found: {CHUNKS_DIR}"
        )

    chunk_files = sorted(
        CHUNKS_DIR.glob("*.json")
    )

    if not chunk_files:
        raise ValueError(
            "No document chunks found."
        )

    all_chunks = []

    for path in chunk_files:

        with open(path, "r", encoding="utf-8") as file:
            chunks = json.load(file)

        if not isinstance(chunks, list):
            raise ValueError(
                f"Invalid chunks file: {path.name}"
            )

        document_id = path.stem

        for chunk in chunks:

            if not isinstance(chunk, dict):
                raise ValueError(
                    f"Invalid chunk in {path.name}"
                )

            text = chunk.get("text")

            if not isinstance(text, str) or not text.strip():
                raise ValueError(
                    f"Invalid text in {path.name}"
                )

            # Avoid modifying the original loaded object.
            chunk = dict(chunk)
            chunk["document_id"] = document_id

            all_chunks.append(chunk)

        print(
            f"Loaded {path.name}: {len(chunks)} chunks"
        )

    print(f"\nTotal chunks: {len(all_chunks)}")

    embeddings = generate_embeddings(
        [chunk["text"] for chunk in all_chunks],
        task_type="RETRIEVAL_DOCUMENT"
    )

    print("Creating separate AWS FAISS index...")

    create_vector_store(
        all_chunks,
        embeddings
    )

    print(
        "\nAWS vector index created successfully."
    )


if __name__ == "__main__":
    rebuild_aws_index()
