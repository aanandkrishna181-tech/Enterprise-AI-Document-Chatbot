
import time
import numpy as np

from google import genai
from google.genai import types

from app.config import GEMINI_API_KEY


MODEL_NAME = "gemini-embedding-001"
EMBEDDING_DIMENSION = 768
BATCH_SIZE = 50

client = genai.Client(api_key=GEMINI_API_KEY)


def generate_embeddings(
    texts,
    task_type="RETRIEVAL_DOCUMENT"
):
    """Generate normalized Gemini embeddings."""

    if not texts:
        return np.empty(
            (0, EMBEDDING_DIMENSION),
            dtype="float32"
        )

    all_embeddings = []

    for start in range(0, len(texts), BATCH_SIZE):

        batch = texts[start:start + BATCH_SIZE]

        for attempt in range(3):
            try:
                response = client.models.embed_content(
                    model=MODEL_NAME,
                    contents=batch,
                    config=types.EmbedContentConfig(
                        task_type=task_type,
                        output_dimensionality=EMBEDDING_DIMENSION
                    )
                )

                if not response.embeddings:
                    raise RuntimeError(
                        "Gemini returned no embeddings."
                    )

                batch_embeddings = [
                    item.values
                    for item in response.embeddings
                ]

                if len(batch_embeddings) != len(batch):
                    raise RuntimeError(
                        "Embedding count does not match input count."
                    )

                all_embeddings.extend(batch_embeddings)
                break

            except Exception:
                if attempt == 2:
                    raise

                time.sleep(2 ** attempt)

    embeddings = np.asarray(
        all_embeddings,
        dtype="float32"
    )

    if embeddings.shape != (
        len(texts),
        EMBEDDING_DIMENSION
    ):
        raise ValueError(
            f"Unexpected embedding shape: {embeddings.shape}"
        )

    norms = np.linalg.norm(
        embeddings,
        axis=1,
        keepdims=True
    )

    if np.any(norms == 0):
        raise ValueError(
            "Gemini returned a zero-length embedding."
        )

    return embeddings / norms
