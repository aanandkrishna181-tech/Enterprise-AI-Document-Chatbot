
import os

EMBEDDING_PROVIDER = os.getenv(
    "EMBEDDING_PROVIDER",
    "local"
).lower()


if EMBEDDING_PROVIDER == "gemini":

    from app.services.embedding_aws import (
        generate_embeddings as generate_gemini_embeddings
    )

    def generate_embeddings(
        texts,
        task_type="RETRIEVAL_DOCUMENT"
    ):
        """Generate embeddings using Gemini for AWS."""

        return generate_gemini_embeddings(
            texts,
            task_type=task_type
        )


elif EMBEDDING_PROVIDER == "local":

    from sentence_transformers import SentenceTransformer

    MODEL_NAME = "all-MiniLM-L6-v2"

    model = SentenceTransformer(MODEL_NAME)

    def generate_embeddings(
        texts,
        task_type="RETRIEVAL_DOCUMENT"
    ):
        """Generate embeddings using the local SentenceTransformer model."""

        if not texts:
            return []

        return model.encode(
            texts,
            convert_to_numpy=True,
            normalize_embeddings=True
        )


else:
    raise ValueError(
        f"Unsupported EMBEDDING_PROVIDER: {EMBEDDING_PROVIDER}"
    )
