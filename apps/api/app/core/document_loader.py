"""Carregamento de documentos com suporte a PDF, TXT e MD."""
import logging
import os
import shutil
from pathlib import Path
from typing import Dict, List

from app.config import SHARED_DIR_NAME

logger = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS = {".txt", ".md", ".pdf"}
PDF_OCR_MAX_PAGES = int(os.getenv("PDF_OCR_MAX_PAGES", "20"))
PDF_OCR_LANG = os.getenv("PDF_OCR_LANG", "por+eng")


def _extract_text_from_pdf_ocr(path: Path) -> str:
    """Fallback OCR para PDFs de imagem (requer tesseract no sistema)."""
    if shutil.which("tesseract") is None:
        logger.warning("Tesseract nao encontrado. OCR de PDF indisponivel para %s", path.name)
        return ""
    try:
        import fitz  # pymupdf

        doc = fitz.open(str(path))
        pages_to_ocr = min(len(doc), max(PDF_OCR_MAX_PAGES, 1))
        logger.info(
            "DocumentLoader: iniciando OCR em %s (%d/%d paginas, lang=%s)",
            path.name,
            pages_to_ocr,
            len(doc),
            PDF_OCR_LANG,
        )
        parts = []
        for i in range(pages_to_ocr):
            page = doc[i]
            text_page = page.get_textpage_ocr(language=PDF_OCR_LANG)
            parts.append(page.get_text(textpage=text_page))
        doc.close()
        text = "\n".join(parts).strip()
        logger.info("DocumentLoader: OCR concluido %s (%d chars)", path.name, len(text))
        return text
    except Exception as e:
        logger.error("Erro no OCR de PDF %s: %s", path, e)
        return ""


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
        stripped = text.strip()
        if stripped:
            logger.info("DocumentLoader: PDF %s extraido (%d chars)", path.name, len(stripped))
            return stripped

        logger.info("DocumentLoader: PDF %s sem texto nativo. Tentando OCR...", path.name)
        return _extract_text_from_pdf_ocr(path)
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
