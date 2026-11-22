
from app.services.embedding import generate_embeddings
from app.services.vector_store import search_vector_store


def retrieve_relevant_chunks(question, top_k=3):
    # Retrieve extra results so we can remove duplicates
    query_embedding = generate_embeddings([question])

    results = search_vector_store(
        query_embedding,
        top_k=top_k * 3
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
            page = chunk.get("page")
        else:
            text = " ".join(str(chunk).split())
            document = "Unknown document"
            page = None

        # Identify duplicate chunks
        chunk_key = (document, page, text)

        if chunk_key in seen_chunks:
            continue

        seen_chunks.add(chunk_key)
        unique_results.append(result)

        if len(unique_results) >= top_k:
            break

    return unique_results
