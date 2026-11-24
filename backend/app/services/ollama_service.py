
import re
import requests

OLLAMA_URL = "http://localhost:11434/api/generate"
MODEL_NAME = "llama3.2:1b"


# AWS services and their documented pipeline roles.
# These are used only when the retrieved context supports them.
AWS_SERVICE_ROLES = {
    "CodeCommit": "Hosts the Git repository; triggers pipeline on push events.",
    "CodeBuild": "Compiles code, runs tests, creates deployment artifacts.",
    "CodePipeline": "Coordinates the flow between pipeline stages.",
    "CodeDeploy": "Deploys artifacts to EC2 with blue/green strategy.",
    "S3": "Stores pipeline artifacts, logs, and build outputs.",
    "CloudWatch": "Collects metrics and logs; triggers alarms on anomalies.",
    "SNS": "Sends email/SMS alerts on pipeline events.",
}


def clean_answer(answer: str) -> str:
    """Remove repeated sentences and excessive blank lines."""

    answer = answer.strip()

    sentences = re.split(r'(?<=[.!?])\s+', answer)

    unique_sentences = []
    seen = set()

    for sentence in sentences:
        sentence = sentence.strip()

        if not sentence:
            continue

        normalized = re.sub(r'\W+', ' ', sentence.lower()).strip()

        if normalized and normalized not in seen:
            seen.add(normalized)
            unique_sentences.append(sentence)

    answer = " ".join(unique_sentences)
    answer = re.sub(r'\n{3,}', '\n\n', answer)

    return answer.strip()


def extract_aws_services(context: str) -> str:
    """
    Extract AWS services from retrieved document context.

    A service is included only if its name appears in the context.
    """

    normalized_context = context.lower()

    service_aliases = {
        "CodeCommit": ["codecommit"],
        "CodeBuild": ["codebuild"],
        "CodePipeline": ["codepipeline"],
        "CodeDeploy": ["codedeploy"],
        "S3": ["amazon s3", "aws s3", "s3 storage", " s3 "],
        "CloudWatch": ["cloudwatch"],
        "SNS": ["amazon sns", "aws sns", "sns notification"],
    }

    found_services = []

    for service, aliases in service_aliases.items():
        if any(alias in normalized_context for alias in aliases):
            found_services.append(service)

    if not found_services:
        return (
            "The retrieved document context does not provide "
            "enough information about AWS services."
        )

    answer_lines = ["**AWS Services Used**", ""]

    for service in found_services:
        answer_lines.append(
            f"- **{service}:** {AWS_SERVICE_ROLES[service]}"
        )

    return "\n".join(answer_lines)


def generate_answer(question: str, context: str) -> str:

    question_lower = question.lower()

    # Use deterministic extraction for AWS service-list questions.
    asks_about_aws_services = (
        "aws service" in question_lower
        or "aws services" in question_lower
    ) and (
        "which" in question_lower
        or "what" in question_lower
        or "purpose" in question_lower
        or "used" in question_lower
    )

    if asks_about_aws_services:
        return extract_aws_services(context)

    prompt = f"""
You are DocuMind, an accurate enterprise document assistant.

Answer the user's question using ONLY the DOCUMENT CONTEXT.

RULES:
1. Use only facts explicitly present in the context.
2. Never invent or assume information.
3. Answer the exact question asked.
4. Do not repeat facts or explanations.
5. Use concise bullet points when appropriate.
6. Keep the answer below 200 words.
7. If the context does not contain enough information, say:
   "The retrieved document context does not provide enough information."
8. Do not include unnecessary introductions or conclusions.

DOCUMENT CONTEXT:
{context}

USER QUESTION:
{question}

Answer:
"""

    try:
        response = requests.post(
            OLLAMA_URL,
            json={
                "model": MODEL_NAME,
                "prompt": prompt,
                "stream": False,
                "options": {
                    "temperature": 0.1,
                    "num_predict": 350,
                    "repeat_penalty": 1.25,
                    "repeat_last_n": 128
                }
            },
            timeout=180
        )

        response.raise_for_status()

        answer = response.json().get("response", "").strip()

        if not answer:
            raise RuntimeError("Ollama returned an empty response.")

        answer = clean_answer(answer)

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
