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


    def test_list_user_chats_filters_by_subject(self):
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
                rag_service.set_chat(
                    "alice",
                    "chat-2",
                    "ALGEBRA_LINEAR",
                    [{"role": "user", "content": "outra materia"}],
                )
                rag_service._chats = {}

                all_chats = rag_service.list_user_chats("alice")
                calc_chats = rag_service.list_user_chats("alice", "CALCULO I")

                self.assertEqual(len(all_chats), 2)
                self.assertEqual(len(calc_chats), 1)
                self.assertEqual(calc_chats[0]["chat_id"], "chat-1")
                self.assertEqual(calc_chats[0]["title"], "primeira pergunta")
        finally:
            rag_service.DATA_DIR = original_data_dir
            rag_service._chats = original_chats


if __name__ == "__main__":
    unittest.main()
