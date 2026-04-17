"""Chunking com consciência semântica (parágrafos, sentenças)."""
from typing import Dict, List


def _split_by_separators(text: str, separators: List[str]) -> List[str]:
    """Divide texto pelos separadores, mantendo o separador no final de cada parte."""
    if not separators:
        return [text] if text.strip() else []
    sep = separators[0]
    rest_seps = separators[1:]
    parts = text.split(sep)
    result = []
    for i, part in enumerate(parts):
        if not part.strip():
            continue
        part_with_sep = part + (sep if i < len(parts) - 1 else "")
        if rest_seps:
            result.extend(_split_by_separators(part_with_sep, rest_seps))
        else:
            result.append(part_with_sep.strip())
    return result


def chunk_text(
    text: str,
    source: str,
    chunk_size: int,
    chunk_overlap: int,
) -> List[Dict[str, str]]:
    """
    Divide texto em chunks preservando separadores semânticos.
    Ordem: parágrafos (\\n\\n), linhas (\\n), sentenças (. ), palavras ( ).
    """
    separators = ["\n\n", "\n", ". ", " "]
    chunks: List[Dict[str, str]] = []
    small_chunks = _split_by_separators(text, separators)

    current = []
    current_len = 0

    for sc in small_chunks:
        words = sc.split()
        sc_len = len(words)

        if current_len + sc_len <= chunk_size:
            current.append(sc)
            current_len += sc_len
        else:
            if current:
                combined = " ".join(current).strip()
                if combined:
                    chunks.append({"text": combined, "source": source})

            if sc_len > chunk_size:
                step = max(chunk_size - chunk_overlap, 1)
                for start in range(0, len(words), step):
                    piece = " ".join(words[start : start + chunk_size]).strip()
                    if piece:
                        chunks.append({"text": piece, "source": source})
                current = []
                current_len = 0
            else:
                current = [sc]
                current_len = sc_len

    if current:
        combined = " ".join(current).strip()
        if combined:
            chunks.append({"text": combined, "source": source})

    if not chunks:
        words = text.split()
        step = max(chunk_size - chunk_overlap, 1)
        for start in range(0, len(words), step):
            piece = " ".join(words[start : start + chunk_size]).strip()
            if piece:
                chunks.append({"text": piece, "source": source})

    return chunks


def chunk_documents(
    docs: List[Dict[str, str]],
    chunk_size: int,
    chunk_overlap: int,
) -> List[Dict[str, str]]:
    """Aplica chunking a uma lista de documentos."""
    chunks: List[Dict[str, str]] = []
    for doc in docs:
        chunks.extend(
            chunk_text(
                doc["text"],
                doc["source"],
                chunk_size,
                chunk_overlap,
            )
        )
    return chunks
