
import json
from pathlib import Path

from app.services.embedding import generate_embeddings
from app.services.vector_store import create_vector_store


BASE_DIR = Path(__file__).resolve().parents[2]
CHUNKS_DIR = BASE_DIR / "chunks"
METADATA_DIR = BASE_DIR / "metadata"


def index_documents():
    """Rebuild the FAISS index using all saved document chunks."""
    return rebuild_index()


def rebuild_index():
    metadata_by_id = {}

    for path in METADATA_DIR.glob("*.json"):
        try:
            with open(path, "r", encoding="utf-8") as file:
                metadata = json.load(file)

            document_id = metadata.get("document_id") or metadata.get("id")

            if document_id:
                metadata_by_id[document_id] = metadata

        except (json.JSONDecodeError, OSError) as error:
            print(f"Skipping metadata {path.name}: {error}")

    all_chunks = []
    skipped_files = []

    for path in CHUNKS_DIR.glob("*.json"):
        print(f"Checking: {path.name}")

        try:
            with open(path, "r", encoding="utf-8") as file:
                chunks = json.load(file)

        except (json.JSONDecodeError, OSError) as error:
            print(f"Skipping {path.name}: {error}")
            continue

        if not isinstance(chunks, list) or not chunks:
            print(f"Skipping empty or invalid file: {path.name}")
            continue

        document_id = path.stem
        metadata = metadata_by_id.get(document_id, {})

        filename = metadata.get("original_filename", path.name)
        file_type = metadata.get(
            "file_type",
            Path(filename).suffix
        ).lower()

        if file_type and not file_type.startswith("."):
            file_type = "." + file_type

        valid_chunks = []

        for chunk in chunks:
            if not isinstance(chunk, dict):
                continue

            text = chunk.get("text", "")

            if not isinstance(text, str) or not text.strip():
                continue

            chunk["document_id"] = document_id
            chunk["original_filename"] = (
                chunk.get("original_filename") or filename
            )

            if "page" not in chunk:
                chunk["page"] = None

            valid_chunks.append(chunk)

        if file_type == ".pdf":
            missing_pages = [
                chunk for chunk in valid_chunks
                if not isinstance(chunk.get("page"), int)
                or chunk.get("page") < 1
            ]

            if missing_pages:
                skipped_files.append(path.name)
                print(
                    f"SKIPPED: {filename} "
                    f"({len(missing_pages)} chunks missing page numbers)"
                )
                continue

        all_chunks.extend(valid_chunks)

        print(
            f"Accepted: {filename} - {len(valid_chunks)} chunks"
        )

    if not all_chunks:
        print("No valid chunks found. Existing index was not rebuilt.")
        return 0

    texts = [chunk["text"] for chunk in all_chunks]

    print(f"\nGenerating embeddings for {len(texts)} chunks...")

    embeddings = generate_embeddings(texts)

    print("Creating fresh FAISS index...")

    create_vector_store(all_chunks, embeddings)

    print("\nRebuild completed!")
    print(f"Total chunks indexed: {len(all_chunks)}")
    print(f"Files skipped: {len(skipped_files)}")

    for filename in skipped_files:
        print(f" - {filename}")

    return len(all_chunks)


if __name__ == "__main__":
    rebuild_index()
