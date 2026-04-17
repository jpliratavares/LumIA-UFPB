"""Carregamento de documentos com suporte a PDF, TXT e MD."""
import logging
from pathlib import Path
from typing import Dict, List

from app.config import SHARED_DIR_NAME

logger = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS = {".txt", ".md", ".pdf"}


def _extract_text_from_pdf(path: Path) -> str:
    """Extrai texto de arquivo PDF."""
    try:
        import fitz  # pymupdf
        doc = fitz.open(str(path))
        total_pages = len(doc)
        logger.info("DocumentLoader: extraindo PDF %s (%d páginas, pode demorar)...", path.name, total_pages)
        parts = []
        for i, page in enumerate(doc):
            parts.append(page.get_text())
            if total_pages > 20 and (i + 1) % 50 == 0:
                logger.info("DocumentLoader: PDF %s - %d/%d páginas extraídas", path.name, i + 1, total_pages)
        doc.close()
        text = "\n".join(parts)
        logger.info("DocumentLoader: PDF %s extraído (%d chars)", path.name, len(text))
        return text.strip()
    except ImportError:
        logger.warning("pymupdf não instalado. PDFs não serão processados.")
        return ""
    except Exception as e:
        logger.error("Erro ao extrair PDF %s: %s", path, e)
        return ""


def _extract_text_from_file(path: Path) -> str:
    """Extrai texto de arquivo conforme extensão."""
    suffix = path.suffix.lower()
    if suffix in (".txt", ".md"):
        return path.read_text(encoding="utf-8", errors="ignore").strip()
    if suffix == ".pdf":
        return _extract_text_from_pdf(path)
    return ""


def load_documents(
    data_dir: Path,
    subject: str = "",
    include_shared: bool = True,
    base_dir: Path | None = None,
) -> List[Dict[str, str]]:
    """
    Carrega documentos de uma matéria.
    Suporta .txt, .md e .pdf (com pymupdf).
    Inclui pasta compartilhada se include_shared=True.
    """
    docs: List[Dict[str, str]] = []

    if data_dir.exists():
        for path in sorted(data_dir.glob("**/*")):
            if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS:
                text = _extract_text_from_file(path)
                if text:
                    source = f"{subject}/{path.name}" if subject else str(path.name)
                    docs.append({"text": text, "source": source})

    if include_shared and subject and base_dir:
        shared_base = base_dir / SHARED_DIR_NAME
        # Tentar subject exato e variações (CALCULO_I vs CALCULO I) para compatibilidade
        candidates = [subject, subject.replace("_", " "), subject.replace(" ", "_")]
        seen_dirs = set()
        for candidate in candidates:
            shared_dir = shared_base / candidate
            if shared_dir.exists() and str(shared_dir) not in seen_dirs:
                seen_dirs.add(str(shared_dir))
                for path in sorted(shared_dir.glob("**/*")):
                    if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS:
                        text = _extract_text_from_file(path)
                        if text:
                            source = f"{subject}/{path.name}"
                            docs.append({"text": text, "source": source})

    logger.info("Documentos carregados para %s: %d arquivos", subject, len(docs))
    return docs
