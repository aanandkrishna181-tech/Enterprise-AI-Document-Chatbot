
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.retrieval import retrieve_relevant_chunks
from app.services.gemini_service import generate_answer as generate_gemini_answer
from app.services.ollama_service import generate_answer as generate_ollama_answer

router = APIRouter()


class ChatRequest(BaseModel):
    question: str = Field(min_length=1)
    top_k: int = Field(default=3, ge=1, le=10)
    provider: str = Field(default="gemini")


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
                "answer": "I could not find relevant information in the uploaded documents.",
                "sources": [],
                "provider": None
            }

        context_parts = []
        sources = []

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

            if text:
                context_parts.append(text)

            sources.append({
                "document": source_name,
                "page": page,
                "score": result["score"]
            })

        context = "\n\n".join(context_parts)

        if not context.strip():
            raise HTTPException(
                status_code=500,
                detail="Retrieved chunks contain no readable text."
            )

        # Step 2: Use the selected AI provider
        if request.provider == "ollama":
            answer = generate_ollama_answer(
                request.question,
                context
            )
            actual_provider = "ollama"
            fallback_used = False

        else:
            # Try Gemini first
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

                # Automatically fall back to Ollama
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

        # Step 3: Return answer and citations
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
            detail="No indexed documents found. Please index documents first."
        )

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Chat processing failed: {str(error)}"
        )
