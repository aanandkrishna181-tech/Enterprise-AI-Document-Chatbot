
import re


def chunk_text(text: str, chunk_size: int = 1500, overlap: int = 250):
    """
    Split document text into chunks while preserving paragraph
    and sentence boundaries wherever possible.
    """

    if not text or not text.strip():
        return []

    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than zero")

    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap must be smaller than chunk_size")

    # Normalize whitespace without removing paragraph boundaries
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    paragraphs = [
        re.sub(r"[ \t]+", " ", p).strip()
        for p in re.split(r"\n\s*\n", text)
        if p.strip()
    ]

    chunks = []
    current = ""

    def split_long_paragraph(paragraph):
        sentences = re.split(r"(?<=[.!?])\s+", paragraph)
        pieces = []
        buffer = ""

        for sentence in sentences:
            if len(sentence) > chunk_size:
                if buffer:
                    pieces.append(buffer)
                    buffer = ""

                for start in range(0, len(sentence), chunk_size - overlap):
                    piece = sentence[start:start + chunk_size].strip()
                    if piece:
                        pieces.append(piece)
                    if start + chunk_size >= len(sentence):
                        break

            elif not buffer:
                buffer = sentence

            elif len(buffer) + len(sentence) + 1 <= chunk_size:
                buffer += " " + sentence

            else:
                pieces.append(buffer)
                buffer = sentence

        if buffer:
            pieces.append(buffer)

        return pieces

    for paragraph in paragraphs:
        if len(paragraph) > chunk_size:
            if current:
                chunks.append(current)
                current = ""

            chunks.extend(split_long_paragraph(paragraph))
            continue

        candidate = f"{current}\n\n{paragraph}" if current else paragraph

        if len(candidate) <= chunk_size:
            current = candidate
        else:
            if current:
                chunks.append(current)

            # Carry a small overlap from the previous chunk
            previous_overlap = current[-overlap:].strip() if current else ""
            current = (
                f"{previous_overlap}\n\n{paragraph}"
                if previous_overlap
                else paragraph
            )

    if current:
        chunks.append(current)

    return chunks
