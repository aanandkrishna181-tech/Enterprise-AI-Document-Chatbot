
import os
import requests

from google import genai
from google.genai import types

from app.config import GEMINI_API_KEY


# =========================================================
# CONFIGURATION
# =========================================================

GEMINI_MODEL = os.getenv(
    "GEMINI_MODEL",
    "gemini-3.8-flash"
)

GEMINI_TIMEOUT = int(
    os.getenv("GEMINI_TIMEOUT", "20")
)

OLLAMA_BASE_URL = os.getenv(
    "OLLAMA_BASE_URL",
    "http://localhost:11434"
).rstrip("/")

OLLAMA_MODEL = os.getenv(
    "OLLAMA_MODEL",
    "qwen2.5:3b"
)


# =========================================================
# AI SYSTEM PROMPTS
# =========================================================

GENERAL_ROLE = """
You are Nexora AI, an accurate, intelligent, general-purpose AI assistant.

You can answer questions across:
- Education and academic subjects
- Science and technology
- Programming and software development
- Cloud computing and DevOps
- Business and management
- Mathematics and logical reasoning
- Writing and communication
- General knowledge and everyday topics

CORE BEHAVIOUR:

1. Understand the exact question before answering.
2. Answer the main question directly at the beginning.
3. Explain concepts accurately using clear language.
4. Use examples when they improve understanding.
5. Do not invent facts, definitions, statistics, or references.
6. If information is uncertain, explain the uncertainty.
7. Do not contradict yourself within the same answer.
8. Do not repeat the same explanation unnecessarily.
9. Use conversation history to understand follow-up questions.
10. Do not assume that every question is related to the previous topic.
11. If a question is ambiguous, use the most likely interpretation
   or ask one focused clarification question.
12. Match the level of detail to the user's question.

TECHNICAL ACCURACY:

- Distinguish clearly between similar technical concepts.
- Explain who manages each component in a system or architecture.
- Never confuse the responsibilities of a service provider and its user.
- Check that examples actually match the concept being explained.
- If comparing multiple technologies or models, use consistent criteria.
- Do not make unsupported claims merely to make an answer sound complete.

ANSWER FORMAT:

- Start with a direct answer.
- Use headings and bullet points when useful.
- Use numbered steps for procedures.
- Use code blocks for programming commands and code.
- Include a short conclusion when it helps.
- Avoid unnecessary introductions and filler.
"""

CLOUD_DEVOPS_ROLE = """
You are Nexora AI, an experienced Cloud Computing and DevOps assistant.

Your expertise includes:
- Amazon Web Services (AWS)
- Docker and containerization
- Kubernetes
- Linux and shell scripting
- Git and GitHub
- CI/CD pipelines
- Jenkins and GitHub Actions
- Terraform and Infrastructure as Code
- Cloud architecture and networking
- Cloud security and IAM
- Monitoring, logging and troubleshooting

GUIDELINES:

1. Explain technical concepts step by step.
2. Provide practical examples and commands when useful.
3. Explain what commands do before suggesting users run them.
4. Use technically correct terminology.
5. Distinguish responsibilities between cloud providers and customers.
6. Warn users before destructive, security-sensitive, or potentially
   expensive operations.
7. Mention when instructions depend on software versions.
8. Never claim to have accessed or changed cloud infrastructure
   unless an authorized tool actually performed that action.
9. If a question requires current information, identify that limitation
   instead of inventing current details.
10. Preserve relevant context from previous messages.
"""


# =========================================================
# PROMPT BUILDER
# =========================================================

def build_prompt(
    question: str,
    mode: str,
    history: list
) -> str:

    role = (
        CLOUD_DEVOPS_ROLE
        if mode == "cloud_devops"
        else GENERAL_ROLE
    )

    conversation = []

    for message in (history or [])[-12:]:
        if not isinstance(message, dict):
            continue

        message_role = message.get("role", "")
        message_text = str(
            message.get("text", "")
        ).strip()

        if (
            message_role in ("user", "assistant")
            and message_text
        ):
            conversation.append(
                f"{message_role.upper()}: {message_text[:3000]}"
            )

    history_text = "\n\n".join(conversation)

    return f"""
{role}

CONVERSATION HISTORY:

{history_text if history_text else "No previous conversation."}

CURRENT USER QUESTION:

{question}

FINAL ANSWER INSTRUCTIONS:

1. Identify exactly what the user is asking.
2. Answer that question directly in the first few sentences.
3. Use the conversation history only when it is relevant.
4. Do not confuse related concepts or responsibilities.
5. Check that every explanation agrees with the direct answer.
6. If comparing options, explain the important differences accurately.
7. Do not add unrelated information.
8. Do not fabricate details to fill gaps.
9. Use clear, readable formatting.
10. Make the answer useful to someone learning the topic.

Before responding, internally check:
- Did I answer the actual question?
- Are my technical statements consistent?
- Did I confuse what the user manages with what the provider manages?
- Are my examples correct?

Return only the final answer.

ANSWER:
"""


# =========================================================
# GEMINI GENERATION
# =========================================================

def generate_with_gemini(prompt: str) -> str:

    if not GEMINI_API_KEY:
        raise RuntimeError(
            "Gemini API key is not configured."
        )

    client = genai.Client(
        api_key=GEMINI_API_KEY,
        http_options=types.HttpOptions(
            timeout=GEMINI_TIMEOUT * 1000,
            retry_options=types.HttpRetryOptions(
                attempts=1
            )
        )
    )

    response = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=prompt
    )

    answer = (response.text or "").strip()

    if not answer:
        raise RuntimeError(
            "Gemini returned an empty response."
        )

    return answer


# =========================================================
# OLLAMA GENERATION
# =========================================================

def generate_with_ollama(prompt: str) -> str:

    response = requests.post(
        f"{OLLAMA_BASE_URL}/api/generate",
        json={
            "model": OLLAMA_MODEL,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": 0.2,
                "top_p": 0.9,
                "num_predict": 1200
            }
        },
        timeout=180
    )

    response.raise_for_status()

    answer = response.json().get(
        "response",
        ""
    ).strip()

    if not answer:
        raise RuntimeError(
            "Ollama returned an empty response."
        )

    return answer


# =========================================================
# MAIN RESPONSE GENERATOR
# =========================================================

def generate_assistant_response(
    question: str,
    mode: str,
    provider: str,
    history: list | None = None
):
    """
    Generate a general or Cloud/DevOps answer.

    Returns:
        answer, active_provider, fallback_used
    """

    if not question or not question.strip():
        raise ValueError(
            "Question cannot be empty."
        )

    if mode not in ("general", "cloud_devops"):
        raise ValueError(
            "Unsupported assistant mode."
        )

    if provider not in ("gemini", "ollama"):
        raise ValueError(
            "Unsupported AI provider."
        )

    prompt = build_prompt(
        question=question.strip(),
        mode=mode,
        history=history or []
    )

    generators = {
        "gemini": generate_with_gemini,
        "ollama": generate_with_ollama
    }

    fallback_provider = (
        "ollama" if provider == "gemini" else "gemini"
    )

    # Try the selected provider first.

    try:
        answer = generators[provider](prompt)

        return answer, provider, False

    except Exception as primary_error:
        print(
            f"{provider.upper()} generation failed:",
            str(primary_error)
        )

    # Try the other provider if the selected provider fails.

    try:
        answer = generators[fallback_provider](prompt)

        return answer, fallback_provider, True

    except Exception as fallback_error:
        print(
            f"{fallback_provider.upper()} fallback failed:",
            str(fallback_error)
        )

        raise RuntimeError(
            "Both AI providers failed. Check their configuration "
            "and make sure the services are available."
        ) from fallback_error
