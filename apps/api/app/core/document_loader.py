"""Document loading for the RAG pipeline."""
import logging
import os
import re
import shutil
from pathlib import Path
from typing import Dict, List

from app.config import ARTICLES_DIR, SHARED_DIR_NAME

logger = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS = {
    ".pdf",
    ".txt",
    ".text",
    ".md",
    ".markdown",
    ".html",
    ".htm",
    ".docx",
    ".rtf",
}
PDF_OCR_MAX_PAGES = int(os.getenv("PDF_OCR_MAX_PAGES", "20"))
PDF_OCR_LANG = os.getenv("PDF_OCR_LANG", "por+eng")


def _extract_text_from_pdf_ocr(path: Path) -> str:
    """Fallback OCR for image-only PDFs. Requires tesseract on the host."""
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
    """Extract text from a PDF file."""
    try:
        import fitz  # pymupdf

        doc = fitz.open(str(path))
        total_pages = len(doc)
        logger.info("DocumentLoader: extraindo PDF %s (%d paginas, pode demorar)...", path.name, total_pages)
        parts = []
        for i, page in enumerate(doc):
            parts.append(page.get_text())
            if total_pages > 20 and (i + 1) % 50 == 0:
                logger.info("DocumentLoader: PDF %s - %d/%d paginas extraidas", path.name, i + 1, total_pages)
        doc.close()
        text = "\n".join(parts)
        stripped = text.strip()
        if stripped:
            logger.info("DocumentLoader: PDF %s extraido (%d chars)", path.name, len(stripped))
            return stripped

        logger.info("DocumentLoader: PDF %s sem texto nativo. Tentando OCR...", path.name)
        return _extract_text_from_pdf_ocr(path)
    except ImportError:
        logger.warning("pymupdf nao instalado. PDFs nao serao processados.")
        return ""
    except Exception as e:
        logger.error("Erro ao extrair PDF %s: %s", path, e)
        return ""


def _extract_text_from_file(path: Path) -> str:
    """Extract text according to file extension."""
    suffix = path.suffix.lower()
    if suffix in (".txt", ".text", ".md", ".markdown"):
        return path.read_text(encoding="utf-8", errors="ignore").strip()
    if suffix == ".pdf":
        return _extract_text_from_pdf(path)
    if suffix in (".html", ".htm"):
        try:
            from bs4 import BeautifulSoup

            soup = BeautifulSoup(path.read_text(encoding="utf-8", errors="ignore"), "html.parser")
            for el in soup(["script", "style", "nav", "footer", "header", "aside", "form"]):
                el.decompose()
            text = soup.get_text(separator="\n", strip=True)
            return "\n".join(line.strip() for line in text.splitlines() if line.strip())
        except Exception as e:
            logger.error("Erro ao extrair HTML %s: %s", path, e)
            return ""
    if suffix == ".docx":
        try:
            from docx import Document

            doc = Document(str(path))
            return "\n".join(p.text for p in doc.paragraphs if p.text.strip()).strip()
        except ImportError:
            logger.warning("python-docx nao instalado. DOCX nao sera processado: %s", path.name)
            return ""
        except Exception as e:
            logger.error("Erro ao extrair DOCX %s: %s", path, e)
            return ""
    if suffix == ".rtf":
        raw = path.read_text(encoding="utf-8", errors="ignore")
        raw = re.sub(r"\\'[0-9a-fA-F]{2}", " ", raw)
        raw = re.sub(r"\\[a-zA-Z]+\d* ?", " ", raw)
        raw = re.sub(r"[{}]", " ", raw)
        return re.sub(r"\s+", " ", raw).strip()
    return ""


def _load_from_dir(data_dir: Path, source_prefix: str = "") -> List[Dict[str, str]]:
    docs: List[Dict[str, str]] = []
    if not data_dir.exists() or data_dir.is_symlink():
        return docs

    for path in sorted(data_dir.glob("**/*")):
        if (path.is_file() and not path.is_symlink()
                and path.resolve().is_relative_to(data_dir.resolve())
                and path.suffix.lower() in SUPPORTED_EXTENSIONS):
            text = _extract_text_from_file(path)
            if text:
                relative = path.relative_to(data_dir).as_posix()
                source = f"{source_prefix}/{relative}" if source_prefix else relative
                docs.append({"text": text, "source": source})
    return docs


def load_documents(
    data_dir: Path,
    subject: str = "",
    include_shared: bool = True,
    base_dir: Path | None = None,
    include_articles: bool = False,
    articles_dir: Path | None = None,
) -> List[Dict[str, str]]:
    """
    Load documents for a subject.
    Supports PDFs, text-like files, HTML, RTF, and DOCX when python-docx is installed.
    Shared subject files and global articles can be included.
    """
    docs: List[Dict[str, str]] = []

    docs.extend(_load_from_dir(data_dir, subject if subject else ""))

    if include_shared and subject and base_dir:
        shared_base = base_dir / SHARED_DIR_NAME
        candidates = [subject, subject.replace("_", " "), subject.replace(" ", "_")]
        seen_dirs = set()
        for candidate in candidates:
            shared_dir = shared_base / candidate
            if shared_dir.exists() and str(shared_dir) not in seen_dirs:
                seen_dirs.add(str(shared_dir))
                docs.extend(_load_from_dir(shared_dir, subject))

    if include_articles:
        article_base = articles_dir or ARTICLES_DIR
        docs.extend(_load_from_dir(article_base, "articles"))

    logger.info("Documentos carregados para %s: %d arquivos", subject, len(docs))
    return docs


def load_article_documents(articles_dir: Path | None = None) -> List[Dict[str, str]]:
    """Load intervention-only article documents from docs/articles."""
    return _load_from_dir(articles_dir or ARTICLES_DIR, "articles")
