
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.retrieval import retrieve_relevant_chunks
from app.services.gemini_service import generate_answer as generate_gemini_answer
from app.services.ollama_service import generate_answer as generate_ollama_answer

router = APIRouter()


class ChatRequest(BaseModel):
    question: str = Field(min_length=1)
    top_k: int = Field(default=2, ge=1, le=10)
    provider: str = Field(default="ollama")


def build_context(results):
    context_parts = []
    sources = []

    seen_texts = set()
    seen_sources = set()

    MAX_CHUNK_LENGTH = 3000

    for result in results:
        chunk = result["chunk"]

        if isinstance(chunk, dict):
            text = chunk.get("text", "")

            source_name = chunk.get(
                "original_filename",
                chunk.get("filename", "Unknown document")
            )

            page = chunk.get("page")

        else:
            text = str(chunk)
            source_name = "Unknown document"
            page = None

        clean_text = " ".join(text.split())

        normalized_text = clean_text.lower()

        if clean_text and normalized_text not in seen_texts:
            seen_texts.add(normalized_text)
            clean_text = clean_text[:MAX_CHUNK_LENGTH]

            context_parts.append(
                f"Document: {source_name}\n"
                f"Page: {page if page is not None else 'Unknown'}\n"
                f"Content:\n{clean_text}"
            )

        source_key = (source_name, page)

        if source_key not in seen_sources:
            seen_sources.add(source_key)

            sources.append({
                "document": source_name,
                "page": page,
                "score": result["score"]
            })

    return "\n\n".join(context_parts), sources


@router.post("/ask")
def ask_question(request: ChatRequest):

    if request.provider not in ["gemini", "ollama"]:
        raise HTTPException(
            status_code=400,
            detail="Provider must be 'gemini' or 'ollama'."
        )

    try:
        # Step 1: Retrieve relevant document chunks
        results = retrieve_relevant_chunks(
            request.question,
            top_k=request.top_k
        )

        if not results:
            return {
                "question": request.question,
                "answer": (
                    "I could not find relevant information "
                    "in the uploaded documents."
                ),
                "sources": [],
                "provider": None
            }

        # Step 2: Build document context
        context, sources = build_context(results)

        if not context.strip():
            raise HTTPException(
                status_code=500,
                detail="Retrieved chunks contain no readable text."
            )

        # Step 3: Debug retrieved information
        print("\n========== RETRIEVED CONTEXT SENT TO AI ==========")

        for index, result in enumerate(results, start=1):
            chunk = result["chunk"]

            if isinstance(chunk, dict):
                document = chunk.get(
                    "original_filename",
                    chunk.get("filename", "Unknown document")
                )
                page = chunk.get("page", "Unknown")
                chunk_text = chunk.get("text", "")
            else:
                document = "Unknown document"
                page = "Unknown"
                chunk_text = str(chunk)

            print(f"\n--- Retrieved Result {index} ---")
            print(f"Document: {document}")
            print(f"Page: {page}")
            print(f"Similarity: {result.get('score', 'Unknown')}")
            print(f"Content:\n{chunk_text}")

        print("\n========== COMPLETE CONTEXT SENT TO AI ==========")
        print(context)
        print("========== END OF RETRIEVED CONTEXT ==========\n")

        # Step 4: Generate answer
        if request.provider == "ollama":

            answer = generate_ollama_answer(
                request.question,
                context
            )

            actual_provider = "ollama"
            fallback_used = False

        else:
            try:
                answer = generate_gemini_answer(
                    request.question,
                    context
                )

                actual_provider = "gemini"
                fallback_used = False

            except Exception as gemini_error:

                print(
                    f"Gemini failed: {gemini_error}. "
                    "Switching to Ollama..."
                )

                try:
                    answer = generate_ollama_answer(
                        request.question,
                        context
                    )

                    actual_provider = "ollama"
                    fallback_used = True

                except Exception as ollama_error:
                    raise HTTPException(
                        status_code=503,
                        detail=(
                            "Gemini and Ollama are both unavailable. "
                            f"Ollama error: {str(ollama_error)}"
                        )
                    )

        # Step 5: Return response
        return {
            "question": request.question,
            "answer": answer,
            "sources": sources,
            "provider": actual_provider,
            "requested_provider": request.provider,
            "fallback_used": fallback_used
        }

    except HTTPException:
        raise

    except FileNotFoundError:
        raise HTTPException(
            status_code=400,
            detail=(
                "No indexed documents found. "
                "Please index documents first."
            )
        )

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Chat processing failed: {str(error)}"
        )
