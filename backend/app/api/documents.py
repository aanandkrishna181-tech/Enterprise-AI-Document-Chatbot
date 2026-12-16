
import json
import hashlib
from pathlib import Path
from uuid import uuid4
from io import BytesIO
from datetime import datetime, timezone

from fastapi import APIRouter, UploadFile, File, HTTPException
from pypdf import PdfReader
from docx import Document

from app.services.chunking import chunk_text
from app.services.indexing import index_documents


router = APIRouter()

BASE_DIR = Path(__file__).resolve().parents[2]

UPLOAD_DIR = BASE_DIR / "uploads"
EXTRACTED_TEXT_DIR = BASE_DIR / "extracted_text"
METADATA_DIR = BASE_DIR / "metadata"
CHUNKS_DIR = BASE_DIR / "chunks"

for directory in [
    UPLOAD_DIR,
    EXTRACTED_TEXT_DIR,
    METADATA_DIR,
    CHUNKS_DIR
]:
    directory.mkdir(parents=True, exist_ok=True)


def calculate_file_hash(content):
    """Generate a SHA-256 fingerprint for uploaded file content."""
    return hashlib.sha256(content).hexdigest()


def find_existing_document(file_hash):
    """
    Find an already uploaded document with identical content.

    Supports both new metadata containing SHA-256 and older
    metadata created before duplicate detection was introduced.
    """

    for metadata_path in METADATA_DIR.glob("*.json"):

        try:
            metadata = json.loads(
                metadata_path.read_text(encoding="utf-8")
            )

            existing_hash = metadata.get("sha256")

            if not existing_hash:
                saved_filename = metadata.get("saved_filename")

                if not saved_filename:
                    continue

                if Path(saved_filename).name != saved_filename:
                    continue

                existing_file = UPLOAD_DIR / saved_filename

                if not existing_file.is_file():
                    continue

                existing_hash = calculate_file_hash(
                    existing_file.read_bytes()
                )

            if existing_hash == file_hash:
                return metadata

        except (OSError, json.JSONDecodeError):
            continue

    return None


@router.get("/list")
def list_documents():

    documents = []

    for file_path in METADATA_DIR.glob("*.json"):

        try:
            metadata = json.loads(
                file_path.read_text(encoding="utf-8")
            )

            documents.append({
                "document_id": metadata.get("document_id"),
                "original_filename": metadata.get("original_filename"),
                "file_type": metadata.get("file_type"),
                "file_size": metadata.get("file_size"),
                "page_count": metadata.get("page_count", 0),
                "chunk_count": metadata.get("chunk_count", 0),
                "uploaded_at": metadata.get("uploaded_at"),
                "status": metadata.get("status", "processed")
            })

        except (json.JSONDecodeError, OSError):
            continue

    documents.sort(
        key=lambda item: item.get("uploaded_at") or "",
        reverse=True
    )

    return {
        "total_documents": len(documents),
        "documents": documents
    }


@router.post("/upload")
async def upload_document(file: UploadFile = File(...)):

    allowed_extensions = [".pdf", ".docx", ".txt"]
    max_file_size = 10 * 1024 * 1024

    if not file.filename:
        raise HTTPException(
            status_code=400,
            detail="A valid filename is required."
        )

    file_extension = Path(file.filename).suffix.lower()

    if file_extension not in allowed_extensions:
        raise HTTPException(
            status_code=400,
            detail="Only PDF, DOCX and TXT files are allowed."
        )

    content = await file.read()

    if not content:
        raise HTTPException(
            status_code=400,
            detail="The uploaded file is empty."
        )

    if len(content) > max_file_size:
        raise HTTPException(
            status_code=400,
            detail="File size must not exceed 10 MB."
        )

    # Identify identical file content before creating a new document.
    file_hash = calculate_file_hash(content)

    existing_document = find_existing_document(file_hash)

    if existing_document:
        return {
            "message": "This document has already been uploaded.",
            "duplicate": True,
            "existing_document_id": existing_document.get("document_id"),
            **existing_document
        }

    document_id = uuid4().hex
    saved_filename = f"{document_id}{file_extension}"

    upload_path = UPLOAD_DIR / saved_filename
    extracted_text_path = EXTRACTED_TEXT_DIR / f"{document_id}.txt"
    metadata_path = METADATA_DIR / f"{document_id}.json"
    chunks_path = CHUNKS_DIR / f"{document_id}.json"

    extracted_text = ""
    page_count = 0

    try:

        # --------------------------------------
        # EXTRACT DOCUMENT TEXT
        # --------------------------------------

        if file_extension == ".pdf":

            reader = PdfReader(BytesIO(content))
            page_count = len(reader.pages)

            extracted_text = "\n\n".join(
                page.extract_text() or ""
                for page in reader.pages
            )

        elif file_extension == ".docx":

            document = Document(BytesIO(content))

            extracted_text = "\n".join(
                paragraph.text
                for paragraph in document.paragraphs
                if paragraph.text.strip()
            )

        elif file_extension == ".txt":

            extracted_text = content.decode("utf-8-sig")

        if not extracted_text.strip():
            raise HTTPException(
                status_code=400,
                detail="No extractable text found in the document."
            )

        # --------------------------------------
        # CREATE DOCUMENT CHUNKS
        # --------------------------------------

        chunks = []

        if file_extension == ".pdf":

            reader = PdfReader(BytesIO(content))

            for page_number, page in enumerate(
                reader.pages,
                start=1
            ):

                page_content = page.extract_text() or ""

                page_chunks = chunk_text(
                    page_content,
                    chunk_size=1500,
                    overlap=250
                )

                # FIX: Keep chunk indexes continuous across PDF pages.
                for text in page_chunks:

                    chunks.append({
                        "document_id": document_id,
                        "original_filename": file.filename,
                        "chunk_index": len(chunks),
                        "page": page_number,
                        "text": text
                    })

        else:

            text_chunks = chunk_text(
                extracted_text,
                chunk_size=1500,
                overlap=250
            )

            for chunk_index, text in enumerate(text_chunks):

                chunks.append({
                    "document_id": document_id,
                    "original_filename": file.filename,
                    "chunk_index": chunk_index,
                    "page": None,
                    "text": text
                })

        if not chunks:
            raise HTTPException(
                status_code=400,
                detail="No searchable text chunks were generated."
            )

        # --------------------------------------
        # SAVE DOCUMENT FILES
        # --------------------------------------

        upload_path.write_bytes(content)

        extracted_text_path.write_text(
            extracted_text,
            encoding="utf-8"
        )

        chunks_path.write_text(
            json.dumps(
                chunks,
                indent=4,
                ensure_ascii=False
            ),
            encoding="utf-8"
        )

        # --------------------------------------
        # SAVE DOCUMENT METADATA
        # --------------------------------------

        metadata = {
            "document_id": document_id,
            "original_filename": file.filename,
            "saved_filename": saved_filename,
            "extracted_text_filename": extracted_text_path.name,
            "chunks_filename": chunks_path.name,
            "file_type": file_extension.replace(".", ""),
            "file_size": len(content),
            "page_count": page_count,
            "character_count": len(extracted_text),
            "chunk_count": len(chunks),
            "sha256": file_hash,
            "uploaded_at": datetime.now(timezone.utc).isoformat(),
            "status": "processed"
        }

        metadata_path.write_text(
            json.dumps(
                metadata,
                indent=4,
                ensure_ascii=False
            ),
            encoding="utf-8"
        )

        # --------------------------------------
        # INDEX DOCUMENT
        # --------------------------------------

        indexed_chunks = index_documents(document_id)

        metadata["indexed_chunk_count"] = indexed_chunks
        metadata["status"] = "indexed"

        metadata_path.write_text(
            json.dumps(
                metadata,
                indent=4,
                ensure_ascii=False
            ),
            encoding="utf-8"
        )

        return {
            "message": "Document uploaded and indexed successfully.",
            "duplicate": False,
            **metadata
        }

    except HTTPException:
        raise

    except Exception as error:

        # Remove incomplete files if processing fails.
        for path in [
            upload_path,
            extracted_text_path,
            chunks_path,
            metadata_path
        ]:

            try:
                if path.exists():
                    path.unlink()
            except OSError:
                pass

        raise HTTPException(
            status_code=500,
            detail=f"Document processing failed: {str(error)}"
        )
