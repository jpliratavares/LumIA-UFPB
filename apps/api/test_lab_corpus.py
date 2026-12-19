"""Shared catalog and retrieval filter tests; no model or vector DB required."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from app.core.vectorstore import VectorStore, ChromaVectorStore, LazyVectorStore
from app.services.materials_service import shared_corpus_files


class CorpusTest(unittest.TestCase):
    def test_discovers_shared_material_only(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            def write(relative, content="lesson"):
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content)
                return path
            material = write("shared/ARQUITETURA/Barramento_de_um_computador.pdf")
            write("shared/ARQUITETURA/subdir/aula.HTML")
            write("shared/ARQUITETURA/_debug_course_before_submenu.html")
            write("shared/ARQUITETURA/debug_course_failed.html")
            write("shared/ARQUITETURA/_materia_encontrada.txt")
            write("shared/ARQUITETURA/_debug/landing.html")
            write("shared/ARQUITETURA/nope.bin")
            write("shared/EMPTY/blank.pdf", "")
            write("shared/TRASH/_materia_encontrada.txt")
            private = write("student/PRIVATE/private.pdf")
            try:
                (material.parent / "linked.pdf").symlink_to(private)
                (root / "shared" / "LINKED").symlink_to(private.parent, target_is_directory=True)
            except OSError:
                # Windows users without symlink permissions still exercise all other filters.
                pass
            self.assertEqual(shared_corpus_files(root), {
                "ARQUITETURA": {"ARQUITETURA/Barramento_de_um_computador.pdf", "ARQUITETURA/subdir/aula.HTML"},
            })
            write("shared/CALCULO/vetores.txt")
            self.assertIn("CALCULO", shared_corpus_files(root))
            material.unlink()
            self.assertNotIn("ARQUITETURA/Barramento_de_um_computador.pdf", shared_corpus_files(root)["ARQUITETURA"])


class Model:
    def encode(self, texts, **kwargs):
        return np.ones((len(texts), 1), dtype="float32")


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.sources = {"A/aula.pdf"}
        self.chunks = [
            {"source": "A/_debug.html", "text": "trash"},
            {"source": "A/aula.pdf", "text": "lesson"},
        ]

    def test_faiss_overfetches_to_find_eligible_hit(self):
        class Index:
            def search(self, query_vec, k):
                return np.array([[0.99, 0.8][:k]]), np.array([[0, 1][:k]])
        store = object.__new__(VectorStore)
        store.index, store.chunks, store.model = Index(), self.chunks, Model()
        self.assertEqual(store.search("q", 1)[0]["source"], "A/_debug.html")
        self.assertEqual(store.search("q", 1, source_filter=self.sources)[0]["source"], "A/aula.pdf")
        self.assertEqual(store.search("q", 1, source_filter=set()), [])

    def test_chroma_filters_by_exact_source_without_rebuilding(self):
        class Collection:
            def count(self):
                return 2
            def query(self, **kwargs):
                if kwargs.get("where") != {"source": {"$in": ["A/aula.pdf"]}}:
                    raise AssertionError(kwargs)
                return {"documents": [["lesson", "trash"]], "metadatas": [[{"source": "A/aula.pdf"}, {"source": "A/_debug.html"}]], "distances": [[0.2, 0.1]]}
        store = object.__new__(ChromaVectorStore)
        store._collection = Collection()
        self.assertEqual([h["source"] for h in store.search("q", 1, source_filter=self.sources)], ["A/aula.pdf"])
        self.assertEqual(store.search("q", 1, source_filter=set()), [])

    def test_lazy_fallback_embeds_only_eligible_chunks(self):
        store = object.__new__(LazyVectorStore)
        store.chunks, store.model = self.chunks, Model()
        with patch.dict("sys.modules", {"rank_bm25": None}):
            self.assertEqual(store.search("q", 1, source_filter=self.sources)[0]["source"], "A/aula.pdf")
            self.assertEqual(store.search("q", 1, source_filter=set()), [])


if __name__ == "__main__":
    unittest.main()
