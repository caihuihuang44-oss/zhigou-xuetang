import os
import unittest
from unittest.mock import MagicMock, patch

from langchain_core.documents import Document

from backend import llm
from backend.knowledge import retrieve_knowledge
from backend.knowledge_core.langchain_retriever import KnowledgeRetriever
from backend.knowledge_core.models import KnowledgeChunk
from backend.knowledge_core.store import knowledge_store


CHUNKS = [
    KnowledgeChunk(id='01_链表.md_chunk_1', filename='01_链表.md', title='单链表插入',
                   content='单链表插入需要先找到插入位置的前驱结点，再修改指针。'),
    KnowledgeChunk(id='04_排序算法.md_chunk_1', filename='04_排序算法.md', title='冒泡排序',
                   content='冒泡排序重复比较相邻元素，把较大的元素逐步移到末尾。'),
]


class LlmBackendTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(setattr, llm, '_langchain_model', None)
        self.addCleanup(setattr, llm, '_sdk_client', None)
        llm._langchain_model = None
        llm._sdk_client = None

    def test_default_backend_uses_langchain_chat_model(self):
        captured = {}

        class FakeMessage:
            content = 'LangChain 回答'

        class FakeModel:
            def __init__(self, **kwargs):
                captured.update(kwargs)

            def invoke(self, messages):
                captured['messages'] = messages
                return FakeMessage()

        with patch.dict(os.environ, {'EDUAGENT_LLM_BACKEND': 'langchain'}), \
                patch('langchain_openai.ChatOpenAI', FakeModel):
            self.assertEqual(llm.call_llm('链表怎么插入？'), 'LangChain 回答')

        self.assertEqual(captured['model'], llm.MODEL_NAME)
        self.assertEqual(captured['temperature'], llm.TEMPERATURE)
        self.assertEqual(captured['timeout'], llm.TIMEOUT_SECONDS)
        self.assertEqual(captured['messages'][0], ('system', llm.SYSTEM_PROMPT))
        self.assertEqual(captured['messages'][1], ('human', '链表怎么插入？'))

    def test_sdk_backend_still_works_for_rollback(self):
        client = MagicMock()
        client.chat.completions.create.return_value.choices = [
            MagicMock(message=MagicMock(content='SDK 回答'))
        ]
        with patch.dict(os.environ, {'EDUAGENT_LLM_BACKEND': 'sdk'}), \
                patch('openai.OpenAI', return_value=client) as factory:
            self.assertEqual(llm.call_llm('问题'), 'SDK 回答')

        self.assertEqual(factory.call_args.kwargs['api_key'], llm.API_KEY)
        sent = client.chat.completions.create.call_args.kwargs
        self.assertEqual(sent['messages'][1], {'role': 'user', 'content': '问题'})
        self.assertEqual(sent['timeout'], llm.TIMEOUT_SECONDS)

    def test_text_blocks_are_flattened(self):
        message = MagicMock()
        message.content = [{'type': 'text', 'text': '第一段'}, {'text': '第二段'}]
        self.assertEqual(llm._message_text(message), '第一段第二段')

    def test_missing_api_key_has_actionable_error(self):
        with patch.object(llm, 'API_KEY', None), \
                patch.dict(os.environ, {'EDUAGENT_LLM_BACKEND': 'sdk'}):
            with self.assertRaisesRegex(RuntimeError, 'LLM_API_KEY'):
                llm.call_llm('问题')


class LangChainRetrieverTests(unittest.TestCase):
    def test_retriever_returns_documents_with_metadata(self):
        with patch.object(knowledge_store, 'get_chunks', return_value=CHUNKS):
            documents = KnowledgeRetriever(top_k=1).invoke('单链表插入')

        self.assertEqual(len(documents), 1)
        self.assertIsInstance(documents[0], Document)
        self.assertIn('前驱', documents[0].page_content)
        self.assertEqual(documents[0].metadata['chunk_id'], '01_链表.md_chunk_1')
        self.assertGreater(documents[0].metadata['score'], 0)

    def test_langchain_path_matches_legacy_contract(self):
        with patch.object(knowledge_store, 'get_chunks', return_value=CHUNKS):
            with patch.dict(os.environ, {'EDUAGENT_RETRIEVER_BACKEND': 'langchain'}):
                modern = retrieve_knowledge('单链表插入', top_k=2)
            with patch.dict(os.environ, {'EDUAGENT_RETRIEVER_BACKEND': 'legacy'}):
                legacy = retrieve_knowledge('单链表插入', top_k=2)

        self.assertEqual(modern, legacy)
        self.assertTrue(modern['sources'])
        self.assertEqual(modern['total_chunks'], len(CHUNKS))

    def test_default_backend_uses_the_langchain_retriever(self):
        with patch.object(knowledge_store, 'get_chunks', return_value=CHUNKS), \
                patch.dict(os.environ, {'EDUAGENT_RETRIEVER_BACKEND': 'langchain'}), \
                patch('backend.knowledge.KnowledgeRetriever',
                      wraps=KnowledgeRetriever) as retriever:
            retrieve_knowledge('单链表插入')

        retriever.assert_called_once()

    def test_legacy_switch_skips_the_langchain_retriever(self):
        with patch.object(knowledge_store, 'get_chunks', return_value=CHUNKS), \
                patch.dict(os.environ, {'EDUAGENT_RETRIEVER_BACKEND': 'legacy'}), \
                patch('backend.knowledge.KnowledgeRetriever',
                      side_effect=AssertionError('retriever must not be used')):
            result = retrieve_knowledge('单链表插入')

        self.assertTrue(result['sources'])
