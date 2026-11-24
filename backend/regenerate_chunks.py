
import json
import shutil
from pathlib import Path
from datetime import datetime

from pypdf import PdfReader

from app.services.chunking import chunk_text
from app.services.indexing import rebuild_index, KEEP_DOCUMENT_IDS


BASE_DIR = Path(__file__).resolve().parent

UPLOAD_DIR = BASE_DIR / "uploads"
CHUNKS_DIR = BASE_DIR / "chunks"
METADATA_DIR = BASE_DIR / "metadata"
VECTOR_DIR = BASE_DIR / "vector_store"

BACKUP_DIR = BASE_DIR / "backup" / datetime.now().strftime(
    "%Y%m%d_%H%M%S"
)


def save_json(path, data):
    temp_path = path.with_suffix(path.suffix + ".tmp")

    temp_path.write_text(
        json.dumps(data, indent=4, ensure_ascii=False),
        encoding="utf-8"
    )

    temp_path.replace(path)


def regenerate_chunks():

    document_backups = []
    vector_backups = []

    BACKUP_DIR.mkdir(parents=True, exist_ok=False)

    try:
        print("\nValidating existing documents...\n")

        documents = []

        # Validate all documents before modifying anything
        for document_id in KEEP_DOCUMENT_IDS:

            metadata_path = METADATA_DIR / f"{document_id}.json"
            chunks_path = CHUNKS_DIR / f"{document_id}.json"

            if not metadata_path.exists():
                raise FileNotFoundError(metadata_path)

            metadata = json.loads(
                metadata_path.read_text(encoding="utf-8")
            )

            saved_filename = metadata.get("saved_filename")

            if not saved_filename:
                raise ValueError(
                    f"Missing saved_filename for {document_id}"
                )

            pdf_path = UPLOAD_DIR / saved_filename

            if not pdf_path.exists():
                raise FileNotFoundError(pdf_path)

            documents.append({
                "document_id": document_id,
                "metadata_path": metadata_path,
                "chunks_path": chunks_path,
                "pdf_path": pdf_path,
                "metadata": metadata
            })

        # Back up existing chunks and metadata
        for item in documents:

            for path in [
                item["chunks_path"],
                item["metadata_path"]
            ]:

                if path.exists():

                    backup_path = BACKUP_DIR / path.name

                    shutil.copy2(path, backup_path)

                    document_backups.append(
                        (path, backup_path)
                    )

        # Back up existing FAISS files
        if VECTOR_DIR.exists():

            vector_backup_dir = BACKUP_DIR / "vector_store"
            vector_backup_dir.mkdir()

            for filename in ["faiss.index", "chunks.json"]:

                source = VECTOR_DIR / filename

                if source.exists():

                    backup_path = vector_backup_dir / filename

                    shutil.copy2(source, backup_path)

                    vector_backups.append(
                        (source, backup_path)
                    )

        print("Backup created successfully.")

        # Regenerate chunks
        for item in documents:

            document_id = item["document_id"]
            pdf_path = item["pdf_path"]
            metadata = item["metadata"]

            print(f"\nProcessing: {metadata['original_filename']}")

            reader = PdfReader(str(pdf_path))

            new_chunks = []

            for page_number, page in enumerate(
                reader.pages, start=1
            ):

                page_content = page.extract_text() or ""

                page_chunks = chunk_text(
                    page_content,
                    chunk_size=1500,
                    overlap=250
                )

                for text in page_chunks:

                    new_chunks.append({
                        "document_id": document_id,
                        "original_filename": metadata["original_filename"],
                        "chunk_index": len(new_chunks),
                        "page": page_number,
                        "text": text
                    })

            if not new_chunks:
                raise ValueError(
                    f"No extractable text: {pdf_path.name}"
                )

            save_json(item["chunks_path"], new_chunks)

            metadata["page_count"] = len(reader.pages)
            metadata["chunk_count"] = len(new_chunks)
            metadata["character_count"] = sum(
                len(chunk["text"]) for chunk in new_chunks
            )
            metadata["status"] = "chunks_regenerated"

            save_json(item["metadata_path"], metadata)

            print(f"Generated {len(new_chunks)} chunks.")

        # Rebuild the FAISS index using the regenerated chunks
        print("\nRebuilding FAISS index...")

        rebuild_index()

        # Update metadata after successful indexing
        for item in documents:

            metadata = item["metadata"]

            metadata["indexed_chunk_count"] = metadata["chunk_count"]
            metadata["status"] = "indexed"

            save_json(item["metadata_path"], metadata)

        print("\nSUCCESS!")
        print("All three PDFs regenerated and indexed.")
        print(f"Backup location: {BACKUP_DIR}")

    except Exception as error:

        print(f"\nERROR: {error}")
        print("Restoring previous files...")

        for original, backup in document_backups:
            shutil.copy2(backup, original)

        # Restore previous vector files
        for original, backup in vector_backups:
            shutil.copy2(backup, original)

        print("Previous files restored.")
        raise


if __name__ == "__main__":
    regenerate_chunks()
