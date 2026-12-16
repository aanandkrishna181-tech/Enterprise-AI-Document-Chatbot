
import re


def chunk_text(
    text: str,
    chunk_size: int = 1500,
    overlap: int = 250
) -> list[str]:
    """
    Split text into overlapping chunks.

    Prefer paragraph, sentence, and word boundaries.
    Enforce the maximum chunk size.
    """

    if not text or not text.strip():
        return []

    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than zero")

    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap must be smaller than chunk_size")

    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()

    chunks = []
    start = 0
    text_length = len(text)

    while start < text_length:

        end = min(start + chunk_size, text_length)

        if end < text_length:
            min_boundary = start + chunk_size // 2
            section = text[min_boundary:end]

            boundaries = list(
                re.finditer(r"\n\n|(?<=[.!?])\s+", section)
            )

            if boundaries:
                end = min_boundary + boundaries[-1].end()
            else:
                boundary = text.rfind(" ", min_boundary, end)
                if boundary > start:
                    end = boundary

        chunk = text[start:end].strip()

        if chunk:
            chunks.append(chunk)

        if end >= text_length:
            break

        target_start = max(start + 1, end - overlap)

        # Move forward to a word boundary.
        while (
            target_start < end
            and not text[target_start - 1].isspace()
        ):
            target_start += 1

        start = target_start

    return chunks
