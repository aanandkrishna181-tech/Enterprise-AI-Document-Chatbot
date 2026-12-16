
import json
import re
import hashlib
from pathlib import Path
from collections import Counter, OrderedDict

import numpy as np

from app.services.embedding import generate_embeddings
from app.services.vector_store import (
    get_indexed_chunks,
    search_vector_store,
)


BASE_DIR = Path(__file__).resolve().parents[2]
CHUNKS_DIR = BASE_DIR / "chunks"

MAX_TOP_K = 50
MAX_DOCUMENTS = 100

# Normal retrieval: conservative filtering.
MIN_COSINE_SIMILARITY = 0.20
MIN_KEYWORD_RELEVANCE = 0.10

# Explicit all-document requests use document profiles instead.
MAX_PROFILE_CHUNKS_PER_DOCUMENT = 2


# =========================================================
# TEXT PROCESSING
# =========================================================

STOP_WORDS = {
    "the", "a", "an", "is", "are", "was", "were",
    "what", "why", "how", "when", "where", "who",
    "which", "whose", "whom", "do", "does", "did",
    "can", "could", "would", "should", "will",
    "explain", "describe", "tell", "me", "about",
    "please", "give", "show", "find", "provide",
    "of", "in", "on", "at", "to", "for", "from",
    "with", "by", "and", "or", "but", "if",
    "this", "that", "these", "those", "it",
    "its", "their", "them", "they", "we", "you",
    "your", "i", "my", "our", "be", "been",
    "being", "as", "than", "then", "also",
    "all", "each", "document", "documents",
    "file", "files", "uploaded", "available",
    "across", "main", "key", "different",
    "difference", "differences", "similarity",
    "similarities", "compare", "comparison",
    "summarize", "summary",
}


def normalize_text(text):
    if not text:
        return ""

    text = str(text).lower()
    text = re.sub(r"[^a-z0-9\s]", " ", text)

    return re.sub(r"\s+", " ", text).strip()


def tokenize(text):
    return [
        word
        for word in normalize_text(text).split()
        if len(word) > 1 and word not in STOP_WORDS
    ]


def get_chunk_text(chunk):
    if isinstance(chunk, dict):
        return str(chunk.get("text", "")).strip()

    return str(chunk).strip()


def get_document_id(chunk):
    if isinstance(chunk, dict):
        return chunk.get("document_id")

    return None


def get_page_number(chunk):
    if isinstance(chunk, dict):
        return chunk.get("page")

    return None


def get_chunk_index(chunk):
    if isinstance(chunk, dict):
        return chunk.get("chunk_index", 0)

    return 0


def get_document_name(chunk):
    if isinstance(chunk, dict):
        return (
            chunk.get("original_filename")
            or chunk.get("filename")
            or "Unknown document"
        )

    return "Unknown document"


def is_valid_chunk(chunk):
    text = get_chunk_text(chunk)
    return bool(text and len(text) >= 10)


# =========================================================
# DOCUMENT FINGERPRINTS
# =========================================================

def build_document_fingerprints(indexed_chunks):
    documents = {}

    for chunk in indexed_chunks:
        if not isinstance(chunk, dict):
            continue

        document_id = get_document_id(chunk)

        if not document_id:
            continue

        documents.setdefault(document_id, []).append(chunk)

    fingerprints = {}

    for document_id, chunks in documents.items():

        ordered_chunks = sorted(
            chunks,
            key=lambda item: (
                int(item.get("chunk_index", 0) or 0),
                str(item.get("page", ""))
            )
        )

        digest = hashlib.sha256()

        for chunk in ordered_chunks:
            encoded = get_chunk_text(chunk).encode("utf-8")

            digest.update(str(len(encoded)).encode("ascii"))
            digest.update(b":")
            digest.update(encoded)
            digest.update(b"\n")

        fingerprints[document_id] = digest.hexdigest()

    return fingerprints


def build_document_aliases(indexed_chunks, fingerprints):
    aliases = {}

    for chunk in indexed_chunks:
        document_id = get_document_id(chunk)

        if not document_id:
            continue

        fingerprint = fingerprints.get(document_id)

        if not fingerprint:
            continue

        filename = get_document_name(chunk)

        aliases.setdefault(fingerprint, set()).add(filename)

    return {
        fingerprint: sorted(names)
        for fingerprint, names in aliases.items()
    }


# =========================================================
# SECTION DEFINITIONS
# =========================================================

SECTION_ALIASES = {
    "abstract": ["abstract", "executive summary"],
    "introduction": ["introduction", "overview", "background"],
    "conclusion": ["conclusion", "concluding remarks", "final remarks"],
    "references": ["references", "bibliography", "works cited"],
    "methodology": ["methodology", "methods", "research methods"],
    "results": ["results", "findings", "observations"],
    "discussion": ["discussion", "analysis"],
    "objectives": ["objectives", "aims", "goals"],
    "scope": ["scope", "scope of the study", "project scope"],
    "limitations": ["limitations", "constraints"],
    "advantages": ["advantages", "benefits"],
    "disadvantages": ["disadvantages", "drawbacks"],
    "requirements": ["requirements", "system requirements"],
    "architecture": ["architecture", "system architecture"],
    "workflow": ["workflow", "process flow", "working process"],
    "future scope": ["future scope", "future work", "future enhancements"],
    "tables": ["tables", "table"],
    "figures": ["figures", "figure", "diagrams", "illustrations"],
}


def detect_document_section(question):
    normalized = normalize_text(question)

    has_section_request = bool(
        re.search(
            r"\b(show|find|give|display|retrieve|explain|"
            r"summarize|describe|what is in|tell me about|"
            r"section|chapter|part|heading)\b",
            normalized
        )
    )

    if not has_section_request:
        return None

    for section, aliases in SECTION_ALIASES.items():
        for alias in aliases:
            pattern = (
                r"(?<![a-z0-9])"
                + re.escape(alias)
                + r"(?![a-z0-9])"
            )

            if re.search(pattern, normalized):
                return section

    return None


def retrieve_document_section(document_id, section_name):
    if not isinstance(document_id, str):
        return []

    if not re.fullmatch(r"[a-fA-F0-9_-]{8,100}", document_id):
        return []

    chunks_file = CHUNKS_DIR / f"{document_id}.json"

    if not chunks_file.is_file():
        return []

    try:
        chunks = json.loads(
            chunks_file.read_text(encoding="utf-8")
        )
    except (json.JSONDecodeError, OSError):
        return []

    if not isinstance(chunks, list):
        return []

    aliases = {
        normalize_text(alias)
        for alias in SECTION_ALIASES.get(section_name, [section_name])
    }

    matches = []

    for chunk in chunks:
        if not isinstance(chunk, dict):
            continue

        if get_document_id(chunk) != document_id:
            continue

        for line in get_chunk_text(chunk).splitlines():
            normalized_line = normalize_text(line)

            normalized_line = re.sub(
                r"^(chapter\s+\d+\s+|\d+(\.\d+)*\s+)",
                "",
                normalized_line
            ).strip()

            if normalized_line in aliases:
                matches.append({
                    "score": 1.0,
                    "chunk": chunk
                })
                break

    return matches


# =========================================================
# RELEVANCE SCORING
# =========================================================

def calculate_keyword_relevance(question, chunk_text):
    question_words = set(tokenize(question))
    chunk_words = tokenize(chunk_text)

    if not question_words or not chunk_words:
        return 0.0

    counts = Counter(chunk_words)

    matched = sum(
        1 for word in question_words if word in counts
    )

    coverage = matched / len(question_words)

    frequency = min(
        sum(counts[word] for word in question_words)
        / len(question_words),
        1.0
    )

    return min(coverage * 0.85 + frequency * 0.15, 1.0)


def calculate_final_score(semantic_score, keyword_score):
    """
    FAISS returns cosine similarity because both vectors
    are normalized before their inner product is calculated.

    Do not map cosine zero to 0.50.
    """

    semantic = max(
        0.0,
        min(1.0, float(semantic_score))
    )

    keyword = max(
        0.0,
        min(1.0, float(keyword_score))
    )

    return semantic * 0.85 + keyword * 0.15


# =========================================================
# BOILERPLATE DETECTION
# =========================================================

def is_boilerplate_chunk(chunk):
    text = normalize_text(get_chunk_text(chunk)[:1000])

    patterns = [
        r"\backnowledg(e)?ments?\b",
        r"\bdeclaration\b",
        r"\btable of contents\b",
        r"\blist of figures\b",
        r"\blist of tables\b",
        r"\blist of abbreviations\b",
        r"\bcertificate\b",
    ]

    return any(
        re.search(pattern, text)
        for pattern in patterns
    )


def is_reference_chunk(chunk):
    text = normalize_text(get_chunk_text(chunk)[:500])

    return bool(
        re.search(
            r"\b(references|bibliography|works cited)\b",
            text
        )
    )


# =========================================================
# RESULT ENRICHMENT
# =========================================================

def enrich_result(result, question, document_id=None):
    chunk = result.get("chunk", {})

    semantic_score = float(result.get("score", 0.0))

    keyword_score = calculate_keyword_relevance(
        question,
        get_chunk_text(chunk)
    )

    final_score = calculate_final_score(
        semantic_score,
        keyword_score
    )

    if is_boilerplate_chunk(chunk):
        final_score *= 0.65

    actual_id = get_document_id(chunk) or document_id

    return {
        "score": final_score,
        "similarity": semantic_score,
        "keyword_score": keyword_score,
        "chunk": chunk,
        "document_id": actual_id,
        "document_name": get_document_name(chunk),
        "page": get_page_number(chunk),
        "chunk_index": get_chunk_index(chunk),
    }


# =========================================================
# DOCUMENT FILTER VALIDATION
# =========================================================

def validate_document_filters(document_id, document_ids):
    if document_id is not None and document_ids is not None:
        raise ValueError(
            "Provide either document_id or document_ids, not both."
        )

    selected = (
        [document_id]
        if document_id is not None
        else document_ids
    )

    if selected is None:
        return None

    if not isinstance(selected, list) or not selected:
        raise ValueError(
            "document_ids must be a non-empty list."
        )

    if len(selected) > MAX_DOCUMENTS:
        raise ValueError(
            f"A maximum of {MAX_DOCUMENTS} documents can be searched."
        )

    for doc_id in selected:
        if not isinstance(doc_id, str):
            raise ValueError("Every document ID must be a string.")

        if not re.fullmatch(r"[a-fA-F0-9_-]{8,100}", doc_id):
            raise ValueError(f"Invalid document ID: {doc_id}")

    if len(set(selected)) != len(selected):
        raise ValueError("Duplicate document IDs are not allowed.")

    for doc_id in selected:
        if not (CHUNKS_DIR / f"{doc_id}.json").is_file():
            raise FileNotFoundError(
                f"Document chunks not found: {doc_id}"
            )

    return set(selected)


# =========================================================
# MULTI-DOCUMENT INTENT
# =========================================================

def is_broad_multi_document_question(question):
    text = normalize_text(question)

    patterns = [
        r"\bcompare\b",
        r"\ball documents\b",
        r"\beach document\b",
        r"\buploaded documents\b",
        r"\bmain topics\b",
        r"\bmain topic\b",
        r"\brelationship between\b",
        r"\bdifferences between\b",
        r"\bsimilarities\b",
        r"\bsummarize all documents\b",
        r"\bsummarize the documents\b",
        r"\bdocuments about\b",
        r"\bcompare all\b",
        r"\bacross all documents\b",
        r"\bacross the documents\b",
        r"\bfrom every document\b",
        r"\bevery uploaded file\b",
        r"\bdocuments available\b",
        r"\bavailable documents\b",
    ]

    return any(re.search(pattern, text) for pattern in patterns)


# =========================================================
# DOCUMENT PROFILE SELECTION
# =========================================================

def profile_quality(chunk):
    """
    Prefer useful explanatory passages over cover pages,
    contents pages and references.
    """

    text = get_chunk_text(chunk)
    normalized = normalize_text(text)

    if not text or is_boilerplate_chunk(chunk):
        return -1.0

    if is_reference_chunk(chunk):
        return -0.5

    quality = min(len(text) / 1800, 1.0) * 0.30

    preferred_terms = [
        "abstract",
        "executive summary",
        "introduction",
        "project overview",
        "system overview",
        "methodology",
        "architecture",
        "implementation",
        "results",
        "conclusion",
    ]

    for term in preferred_terms:
        if term in normalized[:500]:
            quality += 0.35
            break

    if len(text) < 120:
        quality -= 0.25

    if len(text) > 10000:
        quality -= 0.10

    return quality


def build_document_profiles(
    indexed_chunks,
    fingerprints,
    aliases,
    question,
    top_k
):
    """
    For an explicit all-document request, select representative
    evidence from every unique document rather than relying on
    the generic question's semantic ranking.
    """

    documents = OrderedDict()

    for chunk in indexed_chunks:
        if not isinstance(chunk, dict):
            continue

        document_id = get_document_id(chunk)

        if not document_id:
            continue

        fingerprint = fingerprints.get(document_id)

        if not fingerprint:
            continue

        documents.setdefault(fingerprint, []).append(chunk)

    selected = []

    for fingerprint, chunks in documents.items():

        candidates = []

        for chunk in chunks:
            if not is_valid_chunk(chunk):
                continue

            quality = profile_quality(chunk)

            if quality < 0:
                continue

            candidates.append((quality, chunk))

        if not candidates:
            continue

        # Highest quality first. Prefer earlier pages for ties.
        candidates.sort(
            key=lambda item: (
                item[0],
                -int(item[1].get("page", 999999) or 999999)
            ),
            reverse=True
        )

        chosen = []
        seen_text = set()

        for _, chunk in candidates:
            content_hash = hashlib.sha256(
                get_chunk_text(chunk).encode("utf-8")
            ).hexdigest()

            if content_hash in seen_text:
                continue

            seen_text.add(content_hash)
            chosen.append(chunk)

            if len(chosen) >= MAX_PROFILE_CHUNKS_PER_DOCUMENT:
                break

        for chunk in chosen:
            result = {
                "score": 0.0,
                "chunk": chunk
            }

            enriched = enrich_result(
                result,
                question,
                get_document_id(chunk)
            )

            enriched["document_fingerprint"] = fingerprint
            enriched["document_aliases"] = aliases.get(
                fingerprint,
                [get_document_name(chunk)]
            )

            # Mark these as document-profile evidence.
            enriched["profile_evidence"] = True

            selected.append(enriched)

    # Keep at least one representative passage per distinct document.
    # The caller should request enough top_k capacity for its index.
    return selected[:top_k]


# =========================================================
# DUPLICATE CHUNK REMOVAL
# =========================================================

def remove_duplicate_chunks(results):
    unique = []
    seen = set()

    for result in results:
        chunk = result.get("chunk", {})

        fingerprint = (
            result.get("document_fingerprint")
            or result.get("document_id")
        )

        text = get_chunk_text(chunk)

        key = (
            fingerprint,
            hashlib.sha256(text.encode("utf-8")).hexdigest()
        )

        if key in seen:
            continue

        seen.add(key)
        unique.append(result)

    return unique


# =========================================================
# NORMAL RESULT SELECTION
# =========================================================

def select_balanced_results(results, top_k, balance_documents=False):
    """
    Kept for compatibility with existing callers.
    Normal retrieval is relevance-ranked, not force-balanced.
    """

    return results[:top_k]


# =========================================================
# MAIN RETRIEVAL ENGINE
# =========================================================

def retrieve_relevant_chunks(
    question,
    top_k=3,
    document_id=None,
    document_ids=None
):
    question = str(question).strip()

    if not question:
        return []

    if isinstance(top_k, bool) or not isinstance(top_k, int):
        raise ValueError("top_k must be an integer.")

    if top_k <= 0:
        return []

    if top_k > MAX_TOP_K:
        raise ValueError(
            f"top_k cannot exceed {MAX_TOP_K}."
        )

    allowed_ids = validate_document_filters(
        document_id,
        document_ids
    )

    indexed_chunks = get_indexed_chunks()

    if not isinstance(indexed_chunks, list):
        raise RuntimeError("Indexed chunks must be a list.")

    if not indexed_chunks:
        return []

    fingerprints = build_document_fingerprints(indexed_chunks)
    aliases = build_document_aliases(indexed_chunks, fingerprints)

    if allowed_ids is not None:
        indexed_ids = {
            get_document_id(chunk)
            for chunk in indexed_chunks
            if isinstance(chunk, dict)
        }

        missing = allowed_ids - indexed_ids

        if missing:
            raise FileNotFoundError(
                "Selected documents are not indexed: "
                + ", ".join(sorted(missing))
            )

    # Explicit all-document discovery is a separate retrieval path.
    broad_request = (
        allowed_ids is None
        and is_broad_multi_document_question(question)
    )

    if broad_request:
        return build_document_profiles(
            indexed_chunks,
            fingerprints,
            aliases,
            question,
            top_k
        )

    # Query embedding.
    query_embeddings = np.asarray(
        generate_embeddings(
            [question],
            task_type="RETRIEVAL_QUERY"
        ),
        dtype="float32"
    )

    if query_embeddings.ndim == 1:
        query_embeddings = query_embeddings.reshape(1, -1)

    if (
        query_embeddings.ndim != 2
        or query_embeddings.shape[0] != 1
        or query_embeddings.shape[1] == 0
        or not np.isfinite(query_embeddings).all()
    ):
        raise ValueError("The query embedding has an invalid format.")

    raw_results = search_vector_store(
        query_embeddings,
        top_k=len(indexed_chunks)
    )

    filtered = []

    for result in raw_results:
        if not isinstance(result, dict):
            continue

        chunk = result.get("chunk", {})

        if not is_valid_chunk(chunk):
            continue

        current_id = get_document_id(chunk)

        if allowed_ids is not None and current_id not in allowed_ids:
            continue

        enriched = enrich_result(
            result,
            question,
            current_id
        )

        fingerprint = fingerprints.get(current_id, current_id)

        enriched["document_fingerprint"] = fingerprint
        enriched["document_aliases"] = aliases.get(
            fingerprint,
            [get_document_name(chunk)]
        )

        semantic = enriched["similarity"]
        keyword = enriched["keyword_score"]

        # Avoid returning weak semantic matches with no useful
        # lexical overlap. Strong semantic matches can still pass.
        relevant = (
            semantic >= MIN_COSINE_SIMILARITY
            and (
                semantic >= 0.30
                or keyword >= MIN_KEYWORD_RELEVANCE
            )
        )

        if relevant:
            filtered.append(enriched)

    # Explicitly requested sections.
    requested_section = detect_document_section(question)

    if requested_section:
        section_ids = (
            allowed_ids
            if allowed_ids is not None
            else {
                get_document_id(chunk)
                for chunk in indexed_chunks
                if get_document_id(chunk)
            }
        )

        for current_id in section_ids:
            for result in retrieve_document_section(
                current_id,
                requested_section
            ):
                enriched = enrich_result(
                    result,
                    question,
                    current_id
                )

                fingerprint = fingerprints.get(current_id, current_id)

                enriched["document_fingerprint"] = fingerprint
                enriched["document_aliases"] = aliases.get(
                    fingerprint,
                    [get_document_name(result["chunk"])]
                )

                filtered.append(enriched)

    # Remove duplicate content across identical document copies.
    unique_results = remove_duplicate_chunks(filtered)

    # Highest relevance first.
    unique_results.sort(
        key=lambda item: item["score"],
        reverse=True
    )

    return unique_results[:top_k]
