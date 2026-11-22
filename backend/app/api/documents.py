
import json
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


@router.get("/list")
def list_documents():
    documents = []

    for file_path in METADATA_DIR.glob("*.json"):
        try:
            with open(file_path, "r", encoding="utf-8") as file:
                metadata = json.load(file)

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

    document_id = uuid4().hex
    saved_filename = f"{document_id}{file_extension}"

    upload_path = UPLOAD_DIR / saved_filename
    extracted_text_path = EXTRACTED_TEXT_DIR / f"{document_id}.txt"
    metadata_path = METADATA_DIR / f"{document_id}.json"
    chunks_path = CHUNKS_DIR / f"{document_id}.json"

    extracted_text = ""
    page_count = 0

    try:
        # Extract text from PDF
        if file_extension == ".pdf":
            reader = PdfReader(BytesIO(content))
            page_count = len(reader.pages)

            page_texts = []

            for page_number, page in enumerate(reader.pages, start=1):
                page_content = page.extract_text() or ""

                if page_content.strip():
                    page_texts.append({
                        "page": page_number,
                        "text": page_content
                    })

            extracted_text = "\n\n".join(
                item["text"] for item in page_texts
            )

        # Extract text from DOCX
        elif file_extension == ".docx":
            document = Document(BytesIO(content))

            extracted_text = "\n".join(
                paragraph.text
                for paragraph in document.paragraphs
                if paragraph.text.strip()
            )

            page_count = 0

        # Extract text from TXT
        elif file_extension == ".txt":
            extracted_text = content.decode("utf-8-sig")
            page_count = 0

        # Save original document
        upload_path.write_bytes(content)

        # Save extracted text
        extracted_text_path.write_text(
            extracted_text,
            encoding="utf-8"
        )

        # Create chunks
        chunks = []

        if file_extension == ".pdf":
            reader = PdfReader(BytesIO(content))

            for page_number, page in enumerate(reader.pages, start=1):
                page_content = page.extract_text() or ""

                page_chunks = chunk_text(
                    page_content,
                    chunk_size=1000,
                    overlap=200
                )

                for chunk_index, text in enumerate(page_chunks):
                    chunks.append({
                        "document_id": document_id,
                        "original_filename": file.filename,
                        "chunk_index": chunk_index,
                        "page": page_number,
                        "text": text
                    })

        else:
            text_chunks = chunk_text(
                extracted_text,
                chunk_size=1000,
                overlap=200
            )

            for chunk_index, text in enumerate(text_chunks):
                chunks.append({
                    "document_id": document_id,
                    "original_filename": file.filename,
                    "chunk_index": chunk_index,
                    "page": None,
                    "text": text
                })

        # Save chunks
        chunks_path.write_text(
            json.dumps(chunks, indent=4, ensure_ascii=False),
            encoding="utf-8"
        )

        # Save metadata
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
            "uploaded_at": datetime.now(timezone.utc).isoformat(),
            "status": "processed"
        }

        metadata_path.write_text(
            json.dumps(metadata, indent=4, ensure_ascii=False),
            encoding="utf-8"
        )

        # Automatically rebuild the FAISS index
        if chunks:
            indexed_chunks = index_documents()
            metadata["indexed_chunk_count"] = indexed_chunks
            metadata["status"] = "indexed"

            metadata_path.write_text(
                json.dumps(metadata, indent=4, ensure_ascii=False),
                encoding="utf-8"
            )
        else:
            metadata["status"] = "no_extractable_text"

            metadata_path.write_text(
                json.dumps(metadata, indent=4, ensure_ascii=False),
                encoding="utf-8"
            )

        return {
            "message": "Document uploaded successfully.",
            **metadata
        }

    except HTTPException:
        raise

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Document processing failed: {str(error)}"
        )
