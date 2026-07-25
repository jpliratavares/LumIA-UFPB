import tempfile
import unittest
from pathlib import Path

from app.core.document_loader import load_documents


class TestDocumentLoaderArticles(unittest.TestCase):
    def test_load_documents_does_not_include_global_articles_by_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subject_dir = root / "data" / "alice" / "CALCULO_I"
            subject_dir.mkdir(parents=True)
            articles_dir = root / "docs" / "articles"
            articles_dir.mkdir(parents=True)

            (subject_dir / "aula.txt").write_text("conteudo da disciplina", encoding="utf-8")
            (articles_dir / "active-learning.txt").write_text("Freeman active learning", encoding="utf-8")

            docs = load_documents(
                subject_dir,
                subject="CALCULO_I",
                include_shared=False,
                articles_dir=articles_dir,
            )

            sources = {doc["source"] for doc in docs}
            self.assertIn("CALCULO_I/aula.txt", sources)
            self.assertNotIn("articles/active-learning.txt", sources)

    def test_load_documents_includes_global_articles(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subject_dir = root / "data" / "alice" / "CALCULO_I"
            subject_dir.mkdir(parents=True)
            articles_dir = root / "docs" / "articles"
            articles_dir.mkdir(parents=True)

            (subject_dir / "aula.txt").write_text("conteudo da disciplina", encoding="utf-8")
            (articles_dir / "active-learning.txt").write_text("Freeman active learning", encoding="utf-8")

            docs = load_documents(
                subject_dir,
                subject="CALCULO_I",
                include_shared=False,
                include_articles=True,
                articles_dir=articles_dir,
            )

            sources = {doc["source"] for doc in docs}
            self.assertIn("CALCULO_I/aula.txt", sources)
            self.assertIn("articles/active-learning.txt", sources)

    def test_load_documents_extracts_html_articles(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subject_dir = root / "data" / "alice" / "CALCULO_I"
            subject_dir.mkdir(parents=True)
            articles_dir = root / "docs" / "articles"
            articles_dir.mkdir(parents=True)

            (articles_dir / "paper.html").write_text(
                "<html><head><style>.x{}</style></head><body><article>Peer Instruction</article></body></html>",
                encoding="utf-8",
            )

            docs = load_documents(
                subject_dir,
                subject="CALCULO_I",
                include_shared=False,
                include_articles=True,
                articles_dir=articles_dir,
            )

            self.assertEqual(docs[0]["source"], "articles/paper.html")
            self.assertIn("Peer Instruction", docs[0]["text"])


if __name__ == "__main__":
    unittest.main()
