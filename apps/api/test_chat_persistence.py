import tempfile
import unittest
from pathlib import Path

from app.services import rag_service


class TestChatPersistence(unittest.TestCase):
    def test_chat_is_reloaded_from_disk(self):
        original_data_dir = rag_service.DATA_DIR
        original_chats = rag_service._chats

        try:
            with tempfile.TemporaryDirectory() as tmp:
                rag_service.DATA_DIR = Path(tmp)
                rag_service._chats = {}

                rag_service.set_chat(
                    "alice",
                    "chat-1",
                    "CALCULO_I",
                    [{"role": "user", "content": "primeira pergunta"}],
                )
                rag_service._chats = {}

                chat = rag_service.get_chat("alice", "chat-1")

                self.assertIsNotNone(chat)
                self.assertEqual(chat["subject"], "CALCULO_I")
                self.assertEqual(chat["messages"][0]["content"], "primeira pergunta")
        finally:
            rag_service.DATA_DIR = original_data_dir
            rag_service._chats = original_chats

    def test_chat_summaries_are_reloaded_from_disk(self):
        original_data_dir = rag_service.DATA_DIR
        original_chats = rag_service._chats

        try:
            with tempfile.TemporaryDirectory() as tmp:
                rag_service.DATA_DIR = Path(tmp)
                rag_service._chats = {}

                rag_service.set_chat(
                    "alice",
                    "chat-1",
                    "CALCULO_I",
                    [
                        {"role": "user", "content": "Como resolvo uma integral?"},
                        {"role": "assistant", "content": "Vamos por partes."},
                    ],
                )
                rag_service._chats = {}

                summaries = rag_service.list_chat_summaries("alice")

                self.assertEqual(len(summaries), 1)
                self.assertEqual(summaries[0]["chat_id"], "chat-1")
                self.assertEqual(summaries[0]["subject"], "CALCULO_I")
                self.assertEqual(summaries[0]["message_count"], 2)
                self.assertEqual(summaries[0]["preview"], "Como resolvo uma integral?")
                self.assertIn("updated_at", summaries[0])
        finally:
            rag_service.DATA_DIR = original_data_dir
            rag_service._chats = original_chats

    def test_chat_summaries_can_be_scoped_to_subject_and_ignore_empty_chats(self):
        original_data_dir = rag_service.DATA_DIR
        original_chats = rag_service._chats

        try:
            with tempfile.TemporaryDirectory() as tmp:
                rag_service.DATA_DIR = Path(tmp)
                rag_service._chats = {}

                rag_service.set_chat("alice", "empty", "CALCULO_I", [])
                rag_service.set_chat(
                    "alice",
                    "matching",
                    "CALCULO_I",
                    [{"role": "user", "content": "Limites laterais"}],
                )
                rag_service.set_chat(
                    "alice",
                    "other",
                    "FISICA_I",
                    [{"role": "user", "content": "Leis de Newton"}],
                )
                rag_service._chats = {}

                summaries = rag_service.list_chat_summaries("alice", subject="Calculo I")

                self.assertEqual(len(summaries), 1)
                self.assertEqual(summaries[0]["chat_id"], "matching")
                self.assertEqual(summaries[0]["subject"], "CALCULO_I")
                self.assertEqual(summaries[0]["message_count"], 1)
        finally:
            rag_service.DATA_DIR = original_data_dir
            rag_service._chats = original_chats


if __name__ == "__main__":
    unittest.main()
