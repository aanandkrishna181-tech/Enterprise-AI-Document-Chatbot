
import requests

OLLAMA_URL = "http://localhost:11434/api/generate"
MODEL_NAME = "llama3.2:1b"


def generate_answer(question: str, context: str) -> str:
    prompt = f"""
You are DocuMind, an enterprise AI document assistant.

Your task is to answer questions using ONLY the information
provided in the document context below.

IMPORTANT INSTRUCTIONS:

1. Answer the user's question directly.
2. Provide specific names, tools, technologies, and services
   whenever they are mentioned in the context.
3. If the question asks for a list, provide a clear bullet-point list.
4. Explain the purpose of each item when the context supports it.
5. Include relevant details instead of giving vague answers.
6. Do not repeat the question as your answer.
7. Do not invent information or use outside knowledge.
8. If the answer is not available in the context, clearly say:
   "I could not find this information in the uploaded documents."

DOCUMENT CONTEXT:
{context}

USER QUESTION:
{question}

DETAILED ANSWER:
"""

    try:
        response = requests.post(
            OLLAMA_URL,
            json={
                "model": MODEL_NAME,
                "prompt": prompt,
                "stream": False,
                "options": {
                    "temperature": 0.2,
                    "num_predict": 700
                }
            },
            timeout=180
        )

        response.raise_for_status()

        answer = response.json().get("response", "").strip()

        if not answer:
            raise RuntimeError("Ollama returned an empty response.")

        return answer

    except requests.exceptions.ConnectionError:
        raise RuntimeError(
            "Ollama is not running. Please open Ollama and try again."
        )

    except requests.exceptions.Timeout:
        raise RuntimeError(
            "Ollama took too long to respond. Please try again."
        )

    except requests.exceptions.RequestException as error:
        raise RuntimeError(f"Ollama API error: {error}")
