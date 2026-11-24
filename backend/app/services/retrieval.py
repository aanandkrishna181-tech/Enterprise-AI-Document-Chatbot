
import re

from app.services.embedding import generate_embeddings
from app.services.vector_store import search_vector_store


def normalize_text(text):
    """Normalize text for duplicate detection."""
    return re.sub(r"\s+", " ", text.lower()).strip()


def is_glossary_only(text):
    """Identify glossary-only content without useful pipeline details."""

    normalized = text.lower()

    glossary_pattern = r"\b(abbreviations|glossary)\b"

    if not re.search(glossary_pattern, normalized[:600]):
        return False

    technical_indicators = [
        "role in pipeline",
        "pipeline stage",
        "deploys artifacts",
        "stores pipeline artifacts",
        "compiles code",
        "triggers pipeline",
        "coordinates the flow",
        "architecture overview",
        "system architecture",
        "build and test",
    ]

    return not any(
        indicator in normalized
        for indicator in technical_indicators
    )


def is_irrelevant_chunk(text):
    """Remove content that is unlikely to answer document questions."""

    normalized = text.lower()

    irrelevant_indicators = [
        "table of contents",
        "list of figures",
        "list of tables",
        "bibliography",
        "references",
    ]

    return any(
        indicator in normalized[:400]
        for indicator in irrelevant_indicators
    )


def retrieve_relevant_chunks(question, top_k=3):

    query_embedding = generate_embeddings([question])

    # Retrieve additional candidates before filtering.
    results = search_vector_store(
        query_embedding,
        top_k=top_k * 10
    )

    unique_results = []
    seen_chunks = set()

    for result in results:

        chunk = result["chunk"]

        if isinstance(chunk, dict):
            text = " ".join(chunk.get("text", "").split())

            document = chunk.get(
                "original_filename",
                chunk.get("filename", "Unknown document")
            )

        else:
            text = " ".join(str(chunk).split())
            document = "Unknown document"

        if not text:
            continue

        # Remove glossary-only and irrelevant content.
        if is_glossary_only(text):
            continue

        if is_irrelevant_chunk(text):
            continue

        # Remove exact duplicate chunks.
        chunk_key = (document, normalize_text(text))

        if chunk_key in seen_chunks:
            continue

        seen_chunks.add(chunk_key)

        unique_results.append(result)

        if len(unique_results) >= top_k:
            break

    return unique_results
