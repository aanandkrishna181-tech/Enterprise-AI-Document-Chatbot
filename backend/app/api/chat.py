
import json
import re
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.retrieval import (
    retrieve_relevant_chunks,
    detect_document_section,
    is_broad_multi_document_question,
)

from app.services.gemini_service import (
    generate_answer as generate_gemini_answer,
)

from app.services.ollama_service import (
    generate_answer as generate_ollama_answer,
)

from app.services.answer_cleanup import (
    deduplicate_aws_service_list_items,
)


router = APIRouter()

BASE_DIR = Path(__file__).resolve().parents[2]
CHUNKS_DIR = BASE_DIR / "chunks"
METADATA_DIR = BASE_DIR / "metadata"


# ==========================================
# REQUEST MODELS
# ==========================================

class ChatMessage(BaseModel):
    role: str
    text: str = Field(max_length=5000)


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)

    document_id: str | None = Field(
        default=None,
        min_length=8,
        max_length=100,
    )

    document_ids: list[str] | None = Field(
        default=None,
        max_length=100,
    )

    top_k: int = Field(default=3, ge=1, le=30)

    provider: str = Field(default="ollama")

    history: list[ChatMessage] = Field(
        default_factory=list,
        max_length=12,
    )


# ==========================================
# DOCUMENT VALIDATION
# ==========================================

def validate_document(document_id):

    if not isinstance(document_id, str):
        raise HTTPException(
            status_code=400,
            detail="Invalid document ID.",
        )

    if not re.fullmatch(r"[a-fA-F0-9_-]{8,100}", document_id):
        raise HTTPException(
            status_code=400,
            detail="Invalid document ID.",
        )

    chunks_file = CHUNKS_DIR / f"{document_id}.json"

    if not chunks_file.is_file():
        raise HTTPException(
            status_code=404,
            detail=f"Document {document_id} was not found.",
        )

    return True


def validate_document_selection(request):

    if request.document_id and request.document_ids is not None:
        raise HTTPException(
            status_code=400,
            detail="Provide either document_id or document_ids, not both.",
        )

    if request.document_id:
        validate_document(request.document_id)
        return "single", [request.document_id]

    if request.document_ids is not None:

        if not request.document_ids:
            raise HTTPException(
                status_code=400,
                detail="Select at least one document.",
            )

        if len(request.document_ids) != len(set(request.document_ids)):
            raise HTTPException(
                status_code=400,
                detail="Duplicate document IDs are not allowed.",
            )

        for document_id in request.document_ids:
            validate_document(document_id)

        return "selected", request.document_ids

    return "all", None


# ==========================================
# DOCUMENT METADATA LOOKUP
# ==========================================

def load_document_names():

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


# ==========================================
# CONVERSATION MEMORY
# ==========================================

def get_last_user_question(history):

    for message in reversed(history):

        if message.role == "user" and message.text.strip():
            return message.text.strip()

    return None


def extract_previous_topic(previous_question):

    if not previous_question:
        return None

    topic = previous_question.strip()

    topic = re.sub(r'["\']', "", topic)
    topic = re.sub(r"[?.!,]+$", "", topic).strip()

    patterns = [
        r"(?:main\s+)?topic\s+of\s+(?:the\s+)?(.+?)"
        r"(?:\s+(?:document|file|pdf|report|article))?$",

        r"(?:subject|content)\s+of\s+(?:the\s+)?(.+?)"
        r"(?:\s+(?:document|file|pdf|report|article))?$",
    ]

    for pattern in patterns:

        match = re.search(
            pattern,
            topic,
            flags=re.IGNORECASE,
        )

        if match:
            extracted = match.group(1).strip()

            if extracted:
                return extracted

    topic = re.sub(
        r"^(what is|what are|who is|who are|"
        r"explain|tell me about|describe|define)\s+",
        "",
        topic,
        flags=re.IGNORECASE,
    ).strip()

    topic = re.sub(
        r"^(the|a|an)\s+",
        "",
        topic,
        flags=re.IGNORECASE,
    ).strip()

    return topic or None


def rewrite_followup_question(question, history):

    question = question.strip()

    if not history:
        return question

    if detect_document_section(question):
        return question

    previous_question = get_last_user_question(history)

    if not previous_question:
        return question

    topic = extract_previous_topic(previous_question)

    if not topic:
        return question

    followup_patterns = [
        r"\bit\b",
        r"\bthis document\b",
        r"\bthat document\b",
        r"\bthis topic\b",
        r"\bthat topic\b",
        r"\bthis subject\b",
        r"\bthat subject\b",
        r"\bthis process\b",
        r"\bthat process\b",
        r"\bthis tool\b",
        r"\bthat tool\b",
        r"\bthis component\b",
        r"\bthat component\b",
    ]

    is_followup = any(
        re.search(pattern, question, re.IGNORECASE)
        for pattern in followup_patterns
    )

    if len(question.split()) <= 3:
        is_followup = True

    if not is_followup:
        return question

    rewritten = question

    for pattern in followup_patterns:
        rewritten = re.sub(
            pattern,
            topic,
            rewritten,
            count=1,
            flags=re.IGNORECASE,
        )

    if rewritten == question:
        rewritten = f"{question} about {topic}."

    print("\n========== DOCUMENT FOLLOW-UP ==========")
    print("Previous question:", previous_question)
    print("Extracted topic:", topic)
    print("Original question:", question)
    print("Rewritten question:", rewritten)
    print("========================================\n")

    return rewritten


# ==========================================
# BUILD DOCUMENT CONTEXT
# ==========================================

def safe_score(value):

    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def build_context(results, document_names=None):

    if document_names is None:
        document_names = load_document_names()

    context_parts = []
    sources = []
    seen_chunks = set()

    for result in results:

        chunk = result.get("chunk", {})
        score = safe_score(result.get("score", 0))

        if isinstance(chunk, dict):

            text = chunk.get("text", "")
            document_id = chunk.get("document_id")

            source_name = (
                chunk.get("original_filename")
                or chunk.get("filename")
                or document_names.get(document_id)
                or "Unknown document"
            )

            page = chunk.get("page")
            chunk_index = chunk.get("chunk_index")

        else:
            text = str(chunk)
            source_name = "Unknown document"
            page = None
            document_id = None
            chunk_index = None

        text = str(text).strip()

        if not text:
            continue

        # Remove only exact duplicate chunks.
        # Keep identical text on different pages as separate evidence.
        chunk_key = (
            document_id,
            page,
            chunk_index,
            text,
        )

        if chunk_key in seen_chunks:
            continue

        seen_chunks.add(chunk_key)

        page_label = page if page is not None else "Unknown"

        context_parts.append(
            f"DOCUMENT: {source_name}\n"
            f"DOCUMENT ID: {document_id}\n"
            f"PAGE: {page_label}\n"
            f"RELEVANCE SCORE: {score:.4f}\n"
            f"CONTENT:\n{text}"
        )

        sources.append({
            "document": source_name,
            "page": page,
            "score": score,
            "document_id": document_id,
        })

    return "\n\n".join(context_parts), sources


# ==========================================
# ENSURE SOURCE REFERENCES IN API ANSWER
# ==========================================

def add_source_references(answer, sources):
    """
    Ensure that the response visibly identifies retrieved sources.

    This does not claim that every source supports every statement.
    The detailed evidence remains available in the sources array.
    """

    answer = (answer or "").strip()

    if not answer:
        answer = (
            "I could not generate an answer from the retrieved "
            "document content."
        )

    citation_pattern = re.compile(
        r"\[Source:\s*.*?,\s*Page:\s*.*?\]",
        re.IGNORECASE,
    )

    # If the AI already supplied inline citations, preserve them.
    if citation_pattern.search(answer):
        return answer

    unique_sources = []
    seen = set()

    for source in sources:

        filename = source.get("document") or "Unknown document"
        page = source.get("page")

        key = (
            str(filename).strip().lower(),
            str(page).strip().lower() if page is not None else "unknown",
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


# ==========================================
# EMPTY SEARCH RESPONSE
# ==========================================

def empty_search_response(
    question,
    retrieval_question,
    requested_provider,
    search_mode,
    document_id,
    document_ids,
):

    if search_mode == "single":
        message = (
            "I could not find the requested information "
            "in the selected document."
        )

    elif search_mode == "selected":
        message = (
            "I could not find the requested information "
            "in the selected documents."
        )

    else:
        message = (
            "I could not find relevant information "
            "in the indexed documents."
        )

    return {
        "question": question,
        "rewritten_question": retrieval_question,
        "answer": message,
        "sources": [],
        "provider": None,
        "requested_provider": requested_provider,
        "fallback_used": False,
        "document_id": document_id,
        "document_ids": document_ids,
        "search_mode": search_mode,
    }


# ==========================================
# CHAT ENDPOINT
# ==========================================

@router.post("/ask")
def ask_question(request: ChatRequest):

    question = request.question.strip()

    if not question:
        raise HTTPException(
            status_code=400,
            detail="Question cannot be empty.",
        )

    # --------------------------------------
    # VALIDATE PROVIDER
    # --------------------------------------

    requested_provider = request.provider.lower().strip()

    if requested_provider not in ["gemini", "ollama"]:
        raise HTTPException(
            status_code=400,
            detail="Provider must be either 'gemini' or 'ollama'.",
        )

    # --------------------------------------
    # VALIDATE SEARCH SCOPE
    # --------------------------------------

    search_mode, selected_document_ids = (
        validate_document_selection(request)
    )

    print("\n========== DOCUMENT SEARCH ==========")
    print("Search mode:", search_mode)
    print("Selected documents:", selected_document_ids)
    print("=====================================\n")

    # --------------------------------------
    # HISTORY
    # --------------------------------------

    history = [
        message
        for message in request.history
        if message.role in ["user", "assistant"]
    ]

    # --------------------------------------
    # REWRITE FOLLOW-UP
    # --------------------------------------

    retrieval_question = rewrite_followup_question(
        question,
        history,
    )

    # --------------------------------------
    # CHOOSE RETRIEVAL SIZE
    # --------------------------------------

    broad_comparison = (
        search_mode != "single"
        and is_broad_multi_document_question(question)
    )

    retrieval_top_k = request.top_k

    if broad_comparison:
        retrieval_top_k = max(request.top_k, 15)

    # --------------------------------------
    # RETRIEVE DOCUMENT CONTENT
    # --------------------------------------

    try:

        if search_mode == "single":

            results = retrieve_relevant_chunks(
                retrieval_question,
                top_k=retrieval_top_k,
                document_id=selected_document_ids[0],
            )

        elif search_mode == "selected":

            results = retrieve_relevant_chunks(
                retrieval_question,
                top_k=retrieval_top_k,
                document_ids=selected_document_ids,
            )

        else:

            results = retrieve_relevant_chunks(
                retrieval_question,
                top_k=retrieval_top_k,
            )

    except FileNotFoundError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error),
        )

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        )

    except Exception as error:

        print("Document retrieval error:", str(error))

        raise HTTPException(
            status_code=500,
            detail="Document retrieval failed.",
        )

    # --------------------------------------
    # EMPTY RESULTS
    # --------------------------------------

    if not results:

        return empty_search_response(
            question=question,
            retrieval_question=retrieval_question,
            requested_provider=requested_provider,
            search_mode=search_mode,
            document_id=request.document_id,
            document_ids=request.document_ids,
        )

    # --------------------------------------
    # DOCUMENT NAMES
    # --------------------------------------

    document_names = load_document_names()

    # --------------------------------------
    # RETRIEVAL DIAGNOSTICS
    # --------------------------------------

    print("\n========== RETRIEVED DOCUMENT CHUNKS ==========")

    for number, result in enumerate(results, start=1):

        chunk = result.get("chunk", {})

        if isinstance(chunk, dict):

            document_id = chunk.get("document_id")

            source_name = (
                chunk.get("original_filename")
                or chunk.get("filename")
                or document_names.get(document_id)
                or "Unknown document"
            )

            print(f"\nResult {number}")
            print("Score:", result.get("score"))
            print("Document:", source_name)
            print("Page:", chunk.get("page"))
            print("Chunk:", chunk.get("chunk_index"))
            print("Content:", chunk.get("text", "")[:250])

    print("\n========== END RETRIEVAL ==========\n")

    # --------------------------------------
    # BUILD CONTEXT
    # --------------------------------------

    context, sources = build_context(
        results,
        document_names,
    )

    if not context:
        raise HTTPException(
            status_code=404,
            detail="No usable document content was retrieved.",
        )

    print("========== CONTEXT SENT TO AI ==========")
    print(context[:5000])
    print("========================================\n")

    # --------------------------------------
    # GENERATE ANSWER
    # --------------------------------------

    active_provider = requested_provider
    fallback_used = False

    try:

        if requested_provider == "gemini":

            answer = generate_gemini_answer(
                retrieval_question,
                context,
            )

        else:

            answer = generate_ollama_answer(
                retrieval_question,
                context,
            )

    except Exception as primary_error:

        print(
            f"{requested_provider.upper()} generation failed:",
            str(primary_error),
        )

        fallback_used = True

        try:

            if requested_provider == "gemini":

                answer = generate_ollama_answer(
                    retrieval_question,
                    context,
                )

                active_provider = "ollama"

            else:

                answer = generate_gemini_answer(
                    retrieval_question,
                    context,
                )

                active_provider = "gemini"

        except Exception as fallback_error:

            print(
                "Fallback generation failed:",
                str(fallback_error),
            )

            raise HTTPException(
                status_code=500,
                detail=(
                    "Both AI providers failed to generate "
                    "an answer."
                ),
            )

    # --------------------------------------
    # FINAL ANSWER VALIDATION
    # --------------------------------------

    if not isinstance(answer, str) or not answer.strip():
        raise HTTPException(
            status_code=500,
            detail="The AI provider returned an empty answer.",
        )

    # --------------------------------------
    # REMOVE DUPLICATE AWS SERVICES
    # --------------------------------------

    answer = deduplicate_aws_service_list_items(answer)

    # --------------------------------------
    # ADD SOURCE REFERENCES
    # --------------------------------------

    # If inline citations are missing, add the actual retrieved
    # source list at the API layer as a final safeguard.

    answer = add_source_references(
        answer,
        sources,
    )

    print("\n========== FINAL ANSWER ==========")
    print(answer[:3000])
    print("==================================\n")

    # --------------------------------------
    # RESPONSE
    # --------------------------------------

    return {
        "question": question,
        "rewritten_question": retrieval_question,
        "answer": answer,
        "sources": sources,
        "provider": active_provider,
        "requested_provider": requested_provider,
        "fallback_used": fallback_used,
        "document_id": request.document_id,
        "document_ids": request.document_ids,
        "search_mode": search_mode,
    }
