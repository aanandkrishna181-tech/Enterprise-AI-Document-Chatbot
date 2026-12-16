
import json
import re
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.models import User
from app.security import get_current_user

from app.services.general_ai_service import (
    generate_assistant_response,
)

from app.services.retrieval import (
    retrieve_relevant_chunks,
    is_broad_multi_document_question,
)

from app.services.ollama_service import (
    generate_answer as generate_ollama_answer,
)

from app.services.gemini_service import (
    generate_answer as generate_gemini_answer,
)


router = APIRouter()

BASE_DIR = Path(__file__).resolve().parents[2]
METADATA_DIR = BASE_DIR / "metadata"


# =========================================================
# REQUEST MODELS
# =========================================================

class AssistantMessage(BaseModel):
    role: Literal["user", "assistant"]
    text: str = Field(min_length=1, max_length=5000)


class AssistantRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)

    mode: Literal["general", "cloud_devops"] = "general"

    provider: Literal["gemini", "ollama"] = "ollama"

    history: list[AssistantMessage] = Field(
        default_factory=list,
        max_length=12,
    )


# =========================================================
# DOCUMENT QUESTION DETECTION
# =========================================================

def is_document_question(question, history=None):
    """
    Detect questions that should use the shared indexed knowledge base.

    No document upload or user document selection is required.
    """

    question = (question or "").strip().lower()

    patterns = [
        r"\bdocument(s)?\b",
        r"\bfile(s)?\b",
        r"\bpdf(s)?\b",
        r"\breport(s)?\b",
        r"\baccording to\b",
        r"\bbased on the (available|indexed|provided)\b",
        r"\bfrom the (available|indexed|provided)\b",
        r"\bin the (available|indexed|provided)\b",
        r"\bsource(s)?\b",
        r"\bcitation(s)?\b",
        r"\bpage number(s)?\b",
        r"\bcompare\b",
        r"\bcomparison\b",
        r"\bsummarize\b",
        r"\bsummarise\b",
        r"\bmain topic(s)?\b",
        r"\bkey difference(s)?\b",
        r"\bacross the\b",
        r"\bavailable to you\b",
        r"\bindexed knowledge\b",
    ]

    if any(re.search(pattern, question) for pattern in patterns):
        return True

    if history:
        last_assistant_answer = ""

        for message in reversed(history):
            if message.get("role") == "assistant":
                last_assistant_answer = str(
                    message.get("text", "")
                ).lower()
                break

        if (
            "retrieved sources:" in last_assistant_answer
            or "[source:" in last_assistant_answer
        ):
            followup_patterns = [
                r"\bit\b",
                r"\bthat\b",
                r"\bthis\b",
                r"\bmore details\b",
                r"\bexplain further\b",
                r"\bwhat about\b",
                r"\bcontinue\b",
            ]

            if (
                len(question.split()) <= 8
                or any(
                    re.search(pattern, question)
                    for pattern in followup_patterns
                )
            ):
                return True

    return False


# =========================================================
# DOCUMENT METADATA
# =========================================================

def load_document_names():
    """Load filenames associated with indexed document IDs."""

    document_names = {}

    if not METADATA_DIR.exists():
        return document_names

    for metadata_path in METADATA_DIR.glob("*.json"):

        try:
            data = json.loads(
                metadata_path.read_text(encoding="utf-8")
            )

            document_id = data.get("document_id")
            filename = data.get("original_filename")

            if document_id and filename:
                document_names[document_id] = filename

        except (json.JSONDecodeError, OSError) as error:
            print(
                "Metadata loading error:",
                metadata_path.name,
                str(error),
            )

    return document_names


# =========================================================
# DOCUMENT CONTEXT CONSTRUCTION
# =========================================================

def build_document_context(
    results,
    document_names,
    max_chunks_per_document=None,
):
    """
    Build evidence using document fingerprints.

    Identical copies are grouped together.
    Distinct document versions remain separate.
    """

    context_parts = []
    sources = []

    seen_chunks = set()
    seen_sources = set()

    document_chunk_counts = {}

    for result in results:

        chunk = result.get("chunk", {})

        if not isinstance(chunk, dict):
            continue

        content = str(
            chunk.get("text", "")
        ).strip()

        if not content:
            continue

        document_id = (
            chunk.get("document_id")
            or result.get("document_id")
            or "Unknown"
        )

        filename = (
            chunk.get("original_filename")
            or chunk.get("filename")
            or result.get("document_name")
            or document_names.get(document_id)
            or "Unknown document"
        )

        page = (
            chunk.get("page")
            if chunk.get("page") is not None
            else result.get("page")
        )

        score = result.get("score", 0) or 0

        fingerprint = (
            result.get("document_fingerprint")
            or document_id
        )

        current_count = document_chunk_counts.get(
            fingerprint, 0
        )

        if (
            max_chunks_per_document is not None
            and current_count >= max_chunks_per_document
        ):
            continue

        chunk_index = chunk.get("chunk_index")

        chunk_key = (
            fingerprint,
            chunk_index if chunk_index is not None else page,
            content,
        )

        if chunk_key in seen_chunks:
            continue

        seen_chunks.add(chunk_key)

        document_chunk_counts[fingerprint] = (
            current_count + 1
        )

        page_label = (
            page if page is not None else "Unknown"
        )

        context_parts.append(
            f"DOCUMENT: {filename}\n"
            f"DOCUMENT ID: {document_id}\n"
            f"PAGE: {page_label}\n"
            f"RELEVANCE SCORE: {score}\n"
            f"CONTENT:\n{content}"
        )

        source_key = (
            fingerprint,
            filename,
            page,
        )

        if source_key not in seen_sources:

            seen_sources.add(source_key)

            sources.append({
                "document": filename,
                "page": page,
                "score": score,
                "document_id": document_id,
            })

    context = "\n\n---\n\n".join(context_parts)

    return context, sources


# =========================================================
# SOURCE REFERENCES
# =========================================================

def append_source_references(answer, sources):
    """Append source references without duplicating existing citations."""

    answer = (answer or "").strip()

    if not answer:
        answer = (
            "I could not generate an answer from the "
            "retrieved document evidence."
        )

    if not sources:
        return answer

    # Do not append a second retrieved-source section.
    if re.search(
        r"retrieved sources\s*:",
        answer,
        re.IGNORECASE,
    ):
        return answer

    citation_pattern = re.compile(
        r"\[Source:\s*.*?,\s*Page:\s*.*?\]",
        re.IGNORECASE,
    )

    if citation_pattern.search(answer):
        return answer

    unique_sources = []
    seen = set()

    for source in sources:

        filename = source.get(
            "document",
            "Unknown document",
        )

        page = source.get("page")

        key = (
            str(filename).strip().lower(),
            str(page).strip().lower()
            if page is not None
            else "unknown",
        )

        if key in seen:
            continue

        seen.add(key)

        unique_sources.append((filename, page))

    if not unique_sources:
        return answer

    answer += "\n\n**Retrieved sources:**\n"

    for filename, page in unique_sources:

        if page is None:
            answer += f"- {filename}\n"
        else:
            answer += f"- {filename}, Page {page}\n"

    return answer.strip()


# =========================================================
# DOCUMENT ANSWER GENERATION
# =========================================================

def generate_document_answer(question, context, provider):
    """Generate an evidence-grounded answer with provider fallback."""

    generators = {
        "ollama": generate_ollama_answer,
        "gemini": generate_gemini_answer,
    }

    fallback_provider = (
        "gemini" if provider == "ollama" else "ollama"
    )

    try:

        answer = generators[provider](
            question,
            context,
        )

        return answer, provider, False

    except Exception as primary_error:

        print(
            f"{provider.upper()} generation failed:",
            str(primary_error),
        )

        try:

            answer = generators[fallback_provider](
                question,
                context,
            )

            return answer, fallback_provider, True

        except Exception as fallback_error:

            print(
                f"{fallback_provider.upper()} fallback failed:",
                str(fallback_error),
            )

            raise HTTPException(
                status_code=500,
                detail="Both AI providers failed to generate an answer.",
            )


# =========================================================
# EMPTY RETRIEVAL RESPONSE
# =========================================================

def empty_document_response(question, request):

    return {
        "question": question,
        "answer": (
            "I could not find relevant evidence in the "
            "indexed knowledge base. I cannot provide a "
            "document-grounded answer without supporting content."
        ),
        "mode": request.mode,
        "provider": None,
        "requested_provider": request.provider,
        "fallback_used": False,
        "sources": [],
        "search_mode": "all",
    }


# =========================================================
# AUTHENTICATED ASSISTANT ENDPOINT
# =========================================================

@router.post("/ask")
def ask_assistant(
    request: AssistantRequest,
    current_user: User = Depends(get_current_user),
):
    """
    Nexora AI assistant.

    General questions use General AI.
    Document-related questions automatically search
    the shared indexed knowledge base.

    No document upload or selection is required.
    """

    question = request.question.strip()

    if not question:
        raise HTTPException(
            status_code=400,
            detail="Question cannot be empty.",
        )

    provider = request.provider.lower().strip()

    history = [
        message.model_dump()
        for message in request.history
    ]

    try:

        document_mode = is_document_question(
            question,
            history,
        )

        # =================================================
        # DOCUMENT RETRIEVAL
        # =================================================

        if document_mode:

            broad_question = (
                is_broad_multi_document_question(question)
            )

            top_k = 20 if broad_question else 8

            print(
                "Assistant retrieval:",
                "broad" if broad_question else "focused",
                "question:",
                question[:200],
            )

            results = retrieve_relevant_chunks(
                question=question,
                top_k=top_k,
            )

            if not results:
                return empty_document_response(
                    question,
                    request,
                )

            document_names = load_document_names()

            context, sources = build_document_context(
                results,
                document_names,
                max_chunks_per_document=(
                    2 if broad_question else None
                ),
            )

            if not context.strip():

                return {
                    "question": question,
                    "answer": (
                        "Relevant document records were found, "
                        "but usable text evidence was unavailable."
                    ),
                    "mode": request.mode,
                    "provider": None,
                    "requested_provider": provider,
                    "fallback_used": False,
                    "sources": [],
                    "search_mode": "all",
                }

            print(
                "Assistant retrieval results:",
                len(results),
                "retrieved chunks;",
                len(sources),
                "unique document/page sources;",
                len({
                    result.get("document_fingerprint")
                    for result in results
                    if result.get("document_fingerprint")
                }),
                "fingerprints.",
            )

            answer, active_provider, fallback_used = (
                generate_document_answer(
                    question=question,
                    context=context,
                    provider=provider,
                )
            )

            answer = append_source_references(
                answer,
                sources,
            )

            return {
                "question": question,
                "answer": answer,
                "mode": request.mode,
                "provider": active_provider,
                "requested_provider": provider,
                "fallback_used": fallback_used,
                "sources": sources,
                "search_mode": "all",
            }

        # =================================================
        # GENERAL AI
        # =================================================

        answer, active_provider, fallback_used = (
            generate_assistant_response(
                question=question,
                mode=request.mode,
                provider=provider,
                history=history,
            )
        )

        return {
            "question": question,
            "answer": answer,
            "mode": request.mode,
            "provider": active_provider,
            "requested_provider": provider,
            "fallback_used": fallback_used,
            "sources": [],
            "search_mode": "general",
        }

    except HTTPException:
        raise

    except Exception as error:

        print(
            "Assistant request failed:",
            str(error),
        )

        raise HTTPException(
            status_code=500,
            detail="The assistant could not process this request.",
        )
