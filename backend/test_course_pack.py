"""Course pack tests: additive feature, temporary database, no model calls."""
import base64
import copy
import json
import os
import tempfile
import time
import unittest
import uuid
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend import database as db


TEXTBOOK = """# 操作系统

## 第1章 进程管理

进程是资源分配的基本单位，线程是调度单位。进程状态包括就绪、运行和阻塞。
进程控制块 PCB 保存进程的运行现场信息。进程切换需要保存和恢复上下文。

## 第2章 内存管理

分页存储管理把内存划分为大小相等的页框，页表记录页号到页框号的映射。
虚拟内存通过缺页中断按需调入页面，页面置换算法包括 LRU 和 FIFO。

## 第3章 死锁

死锁的四个必要条件：互斥、占有并等待、不可抢占、循环等待。
银行家算法通过安全性检查避免死锁，资源分配图可以判断是否出现环路。
""" + "操作系统需要处理并发、同步与资源调度，并通过信号量实现互斥。" * 10

MODEL_PROFILE = {
    "course_name": "操作系统",
    "code_language": "C",
    "summary": "操作系统的进程、内存与死锁。",
    "chapters": [
        {"title": "进程管理", "knowledge_points": ["PCB", "进程状态"]},
        {"title": "内存管理", "knowledge_points": ["页表"]},
        {"title": "死锁", "knowledge_points": ["银行家算法"]},
    ],
    "terminology": ["PCB", "页表", "死锁", "银行家算法"],
    "question_mix": {"choice": 3, "judge": 1, "blank": 1, "coding": 1},
    "supports_animation": False,
    "supports_programming": True,
}

SNAPSHOT = {
    "profile": {"weak_points": ["死锁"], "learning_goal": "复习"},
    "diagnosis": {"diagnosis": [{"knowledge_point": "死锁", "priority": "高"}]},
    "plan": "# 学习路径\n第一天复习死锁",
    "resources": {"doc": "讲解", "mindmap": "导图",
                  "quiz": {"questions": [{"question": "测试题", "answer": "A",
                                          "options": ["A", "B"]}]},
                  "code": "int main() {}", "reading": "拓展阅读"},
    "knowledge_sources": [{"filename": "操作系统", "chunk_id": "1", "preview": "来源"}],
    "verify": {"passed": True},
}


class CoursePackApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        db_patch = patch.object(db, 'DB_PATH', Path(self.temp.name) / 'courses.db')
        db_patch.start()
        self.addCleanup(db_patch.stop)
        demo_patch = patch.dict(os.environ, {'EDUAGENT_DEMO_MODE': '1'})
        demo_patch.start()
        self.addCleanup(demo_patch.stop)

        db.init_database()
        from backend.course_pack import retrieval, storage
        retrieval._CACHE.clear()
        self.addCleanup(retrieval._CACHE.clear)

        from backend.main import app
        self.client = TestClient(app)
        self.headers = self.login('student1', '111111')
        self.storage = storage

    def login(self, username, password):
        result = self.client.post('/api/login', json={'username': username, 'password': password})
        self.assertEqual(result.status_code, 200, result.text)
        return {'Authorization': 'Bearer ' + result.json()['access_token']}

    def upload(self, content=TEXTBOOK, build_profile=False, name='操作系统', filename='os.md',
               headers=None):
        response = self.client.post('/api/courses', headers=headers or self.headers, json={
            'name': name, 'filename': filename, 'content': content,
            'build_profile': build_profile})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()['data']

    def wait_for_build(self, course_id, timeout=20.0):
        deadline = time.time() + timeout
        status = {}
        while time.time() < deadline:
            status = self.client.get(f'/api/courses/{course_id}/status',
                                     headers=self.headers).json()['data']
            if status['status'] != 'processing':
                return status
            time.sleep(0.05)
        self.fail(f'course build did not finish: {status}')

    def test_upload_builds_chunks_and_offline_profile(self):
        data = self.upload()
        self.assertEqual(data['status'], 'ready')
        self.assertEqual(data['profile_source'], 'fallback')
        self.assertGreaterEqual(data['chunk_count'], 3)

        listing = self.client.get('/api/courses', headers=self.headers).json()['data']
        self.assertEqual([course['id'] for course in listing], [data['course_id']])

        detail = self.client.get(f"/api/courses/{data['course_id']}",
                                 headers=self.headers).json()['data']
        titles = [chapter['title'] for chapter in detail['profile']['chapters']]
        self.assertIn('第1章 进程管理', titles)
        self.assertGreaterEqual(detail['chunk_count'], 3)

    def test_query_keeps_the_legacy_response_contract(self):
        data = self.upload()
        body = {'query': '死锁的四个必要条件', 'top_k': 3}
        response = self.client.post(f"/api/courses/{data['course_id']}/query",
                                    headers=self.headers, json=body)
        self.assertEqual(response.status_code, 200, response.text)
        payload = response.json()['data']

        from backend.knowledge import retrieve_knowledge
        legacy_keys = set(retrieve_knowledge('死锁').keys())
        self.assertTrue(legacy_keys <= set(payload.keys()))
        self.assertGreaterEqual(len(payload['sources']), 1)
        self.assertIn('死锁', payload['context'])
        self.assertEqual(payload['course_id'], data['course_id'])

    def test_profile_uses_model_json_when_available(self):
        with patch('backend.course_pack.builder.call_llm',
                   return_value=json.dumps(MODEL_PROFILE, ensure_ascii=False)):
            data = self.upload(build_profile=True)
        self.assertEqual(data['profile_source'], 'model')
        self.assertEqual(data['profile']['code_language'], 'C')
        self.assertEqual([c['title'] for c in data['profile']['chapters']],
                         ['进程管理', '内存管理', '死锁'])

    def test_profile_falls_back_when_model_returns_garbage(self):
        with patch('backend.course_pack.builder.call_llm', return_value='not json'):
            data = self.upload(build_profile=True)
        self.assertEqual(data['profile_source'], 'fallback')
        self.assertTrue(data['profile']['chapters'])

    def test_rebuild_profile_endpoint_updates_source(self):
        data = self.upload()
        with patch('backend.course_pack.builder.call_llm',
                   return_value=json.dumps(MODEL_PROFILE, ensure_ascii=False)):
            response = self.client.post(f"/api/courses/{data['course_id']}/profile",
                                        headers=self.headers, json={})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['data']['source'], 'model')

    def test_other_user_cannot_read_query_or_delete_course(self):
        data = self.upload()
        other = self.login('student2', '222222')
        course_id = data['course_id']
        self.assertEqual(self.client.get(f'/api/courses/{course_id}',
                                         headers=other).status_code, 404)
        self.assertEqual(self.client.post(f'/api/courses/{course_id}/query', headers=other,
                                          json={'query': '死锁'}).status_code, 404)
        self.assertEqual(self.client.delete(f'/api/courses/{course_id}',
                                            headers=other).status_code, 404)
        self.assertEqual(self.client.get('/api/courses', headers=other).json()['data'], [])

    def test_upload_requires_auth(self):
        response = self.client.post('/api/courses', json={
            'name': '操作系统', 'content': TEXTBOOK, 'filename': 'os.md'})
        self.assertEqual(response.status_code, 401)

    def test_unsupported_format_and_short_text_are_rejected(self):
        wrong = self.client.post('/api/courses', headers=self.headers, json={
            'name': '操作系统', 'filename': 'os.epub', 'content': TEXTBOOK})
        self.assertEqual(wrong.status_code, 400)
        self.assertIn('仅支持', wrong.json()['detail'])

        short = self.client.post('/api/courses', headers=self.headers, json={
            'name': '操作系统', 'filename': 'os.md', 'content': '# 短\n\n太短了'})
        self.assertEqual(short.status_code, 400)
        self.assertIn('过短', short.json()['detail'])

    def test_delete_removes_course_and_chunks(self):
        data = self.upload()
        course_id = data['course_id']
        deleted = self.client.delete(f'/api/courses/{course_id}', headers=self.headers)
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(self.client.get(f'/api/courses/{course_id}',
                                         headers=self.headers).status_code, 404)
        self.assertEqual(self.storage.count_chunks(course_id), 0)

    def test_chunking_is_heading_aware_and_bounded(self):
        from backend.course_pack import builder
        chunks = builder.build_chunks(TEXTBOOK)
        self.assertGreaterEqual(len(chunks), 3)
        for chunk in chunks:
            self.assertLessEqual(len(chunk['content']), builder.MAX_CHUNK_CHARS)
        chapters = {chunk['chapter'] for chunk in chunks}
        self.assertIn('第1章 进程管理', chapters)
        self.assertIn('第3章 死锁', chapters)

    def test_course_context_block_only_prepends_when_profile_exists(self):
        from backend.course_pack.prompts import apply_course_context
        profile = {
            'course_name': '操作系统', 'code_language': 'C',
            'chapters': [{'title': '进程管理'}], 'terminology': ['PCB'],
            'question_mix': {'choice': 3, 'judge': 1, 'blank': 1, 'coding': 0},
            'supports_programming': False, 'supports_animation': False,
        }
        prompt = apply_course_context('课程必须围绕《数据结构》', profile)
        self.assertIn('操作系统', prompt)
        self.assertIn('一律指当前课程', prompt)
        self.assertIn('不要求生成编程题', prompt)
        self.assertEqual(apply_course_context('原样提示词', None), '原样提示词')

    def test_full_generate_keeps_legacy_call_and_passes_course_when_requested(self):
        data = self.upload()
        course_id = data['course_id']

        with patch('backend.main.run_full_agent',
                   return_value=copy.deepcopy(SNAPSHOT)) as agent:
            legacy = self.client.post('/api/agent/full-generate', headers=self.headers,
                                      json={'student_id': '1', 'message': '复习链表'})
        self.assertEqual(legacy.status_code, 200, legacy.text)
        agent.assert_called_once_with('复习链表')

        with patch('backend.main.run_full_agent',
                   return_value=copy.deepcopy(SNAPSHOT)) as agent:
            scoped = self.client.post('/api/agent/full-generate', headers=self.headers,
                                      json={'student_id': '1', 'message': '复习死锁',
                                            'course_id': course_id})
        self.assertEqual(scoped.status_code, 200, scoped.text)
        agent.assert_called_once_with('复习死锁', course_id=course_id)

        with closing(db.get_connection()) as conn:
            row = conn.execute('SELECT course_id FROM learning_plans ORDER BY id DESC'
                               ' LIMIT 1').fetchone()
        self.assertEqual(row['course_id'], course_id)

        history = self.client.get('/api/student/1', headers=self.headers).json()
        self.assertEqual(history['plans'][0]['course_id'], course_id)

    def test_student_history_is_scoped_by_course_and_returns_the_course_portrait(self):
        course = self.upload()
        course_id = course['course_id']
        with patch('backend.main.run_full_agent', return_value=copy.deepcopy(SNAPSHOT)):
            legacy = self.client.post('/api/agent/full-generate', headers=self.headers,
                                      json={'student_id': '1', 'message': '复习链表'}).json()
            scoped = self.client.post('/api/agent/full-generate', headers=self.headers,
                                      json={'student_id': '1', 'message': '复习死锁',
                                            'course_id': course_id}).json()
        attempts = {}
        for key, plan in (('builtin', legacy), ('course', scoped)):
            submitted = self.client.post('/api/quiz/submit', headers=self.headers, json={
                'plan_id': plan['plan_id'], 'submission_id': str(uuid.uuid4()),
                'answers': [{'question_index': 0, 'answer': 'B'}]})
            self.assertEqual(submitted.status_code, 200, submitted.text)
            attempts[key] = submitted.json()['attempt_id']

        history = self.client.get('/api/student/1', headers=self.headers).json()
        self.assertEqual(history['course_id'], course_id)
        self.assertEqual(history['course']['name'], '操作系统')
        self.assertFalse(history['course']['builtin'])
        self.assertEqual(history['course_profile']['course_name'], '操作系统')
        self.assertEqual({item['id'] for item in history['history_courses']},
                         {0, course_id})
        self.assertEqual({item['plan_id'] for item in history['quiz_history']},
                         {legacy['plan_id'], scoped['plan_id']})
        self.assertEqual(history['profile']['latest_assessment']['attempt_id'],
                         attempts['course'])

        builtin = self.client.get('/api/student/1?course_id=0', headers=self.headers).json()
        self.assertTrue(builtin['course']['builtin'])
        self.assertIsNone(builtin['course_profile'])
        self.assertEqual([plan['id'] for plan in builtin['plans']], [legacy['plan_id']])
        self.assertEqual([item['plan_id'] for item in builtin['quiz_history']],
                         [legacy['plan_id']])
        self.assertEqual(builtin['profile']['latest_assessment']['attempt_id'],
                         attempts['builtin'])

        scoped_history = self.client.get(f'/api/student/1?course_id={course_id}',
                                         headers=self.headers).json()
        self.assertEqual([plan['id'] for plan in scoped_history['plans']],
                         [scoped['plan_id']])
        self.assertEqual([item['plan_id'] for item in scoped_history['quiz_history']],
                         [scoped['plan_id']])
        self.assertTrue(scoped_history['wrong_answers'])
        self.assertTrue(all(item['plan_id'] == scoped['plan_id']
                            for item in scoped_history['wrong_answers']))
        self.assertEqual(scoped_history['profile']['latest_assessment']['attempt_id'],
                         attempts['course'])

        other = self.login('student2', '222222')
        self.assertEqual(self.client.get(f'/api/student/2?course_id={course_id}',
                                         headers=other).status_code, 404)
        self.assertEqual(self.client.get('/api/student/1?course_id=9999',
                                         headers=self.headers).status_code, 404)

    def test_agent_retrieves_from_the_course_pack(self):
        from backend import agent
        data = self.upload()
        with patch('backend.agent.call_llm', return_value='{}'):
            result = agent.run_full_agent('我想复习死锁', course_id=data['course_id'])
        sources = result['knowledge_sources']
        self.assertTrue(sources)
        self.assertEqual(sources[0]['filename'], '操作系统')

    def test_unknown_course_raises_before_calling_the_model(self):
        from backend import agent
        with patch('backend.agent.call_llm') as model:
            with self.assertRaises(ValueError):
                agent.run_full_agent('复习死锁', course_id=9999)
        model.assert_not_called()


    def test_docx_upload_is_parsed_into_chapters(self):
        from io import BytesIO
        from docx import Document

        document = Document()
        document.add_heading('操作系统', level=1)
        document.add_heading('第1章 进程管理', level=2)
        document.add_paragraph('进程是资源分配的基本单位，线程是调度单位。' * 8)
        document.add_heading('第2章 内存管理', level=2)
        document.add_paragraph('分页存储管理把内存划分为大小相等的页框。' * 8)
        buffer = BytesIO()
        document.save(buffer)
        encoded = base64.b64encode(buffer.getvalue()).decode()

        response = self.client.post('/api/courses', headers=self.headers, json={
            'name': '操作系统', 'filename': 'os.docx',
            'content_base64': encoded, 'build_profile': False})
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()['data']
        self.assertEqual(data['format'], 'docx')
        self.assertGreaterEqual(data['chunk_count'], 2)
        titles = [chapter['title'] for chapter in data['profile']['chapters']]
        self.assertIn('第1章 进程管理', titles)

    def test_pdf_without_text_layer_is_rejected(self):
        from io import BytesIO
        from pypdf import PdfWriter

        writer = PdfWriter()
        writer.add_blank_page(width=200, height=200)
        buffer = BytesIO()
        writer.write(buffer)
        encoded = base64.b64encode(buffer.getvalue()).decode()

        response = self.client.post('/api/courses', headers=self.headers, json={
            'name': '扫描件', 'filename': 'scan.pdf',
            'content_base64': encoded, 'build_profile': False})
        self.assertEqual(response.status_code, 400)
        self.assertIn('扫描件', response.json()['detail'])

    def test_pdf_outline_becomes_markdown_headings(self):
        from backend.course_pack import parser

        encoded = base64.b64encode(b'%PDF-1.4 fake body').decode()
        page_text = '计数器与进程调度需要保存现场并恢复上下文。' * 12

        class FakePage:
            def extract_text(self):
                return page_text

        class FakeReader:
            def __init__(self, *_args, **_kwargs):
                self.pages = [FakePage(), FakePage()]
                self.outline = [{'/Title': '第1章 进程管理'}]

            def get_destination_page_number(self, _item):
                return 0

        with patch('backend.course_pack.parser.PdfReader', FakeReader):
            parsed = parser.parse_payload('book.pdf', '', encoded)

        self.assertEqual(parsed.pages, 2)
        self.assertIn('## 第1章 进程管理', parsed.text)

    def test_payload_requires_exactly_one_of_text_or_base64(self):
        response = self.client.post('/api/courses', headers=self.headers, json={
            'name': '缺少内容', 'filename': 'os.md'})
        self.assertEqual(response.status_code, 422)

        both = self.client.post('/api/courses', headers=self.headers, json={
            'name': '重复内容', 'filename': 'os.md',
            'content': TEXTBOOK, 'content_base64': base64.b64encode(b'x').decode()})
        self.assertEqual(both.status_code, 422)


    def test_retrieval_focuses_on_the_matching_chapter(self):
        keywords = ['进程调度', '内存分页', '文件系统', '网络协议', '数据库事务', '编译优化']
        parts = ['# 综合课程']
        for index, keyword in enumerate(keywords, start=1):
            parts.append(f'## 第{index}章 {keyword}')
            parts.append((f'{keyword}的核心原理与操作步骤。'
                          f'{keyword}需要结合状态变化逐步分析。') * 8)
        data = self.upload(content='\n\n'.join(parts), name='综合课程', filename='book.md')

        response = self.client.post(f"/api/courses/{data['course_id']}/query",
                                    headers=self.headers,
                                    json={'query': '数据库事务的隔离级别和提交规则', 'top_k': 3})
        payload = response.json()['data']
        self.assertTrue(payload['sources'])
        self.assertEqual(payload['sources'][0]['chapter'], '第5章 数据库事务')
        self.assertEqual(payload['chapters'][0]['chapter'], '第5章 数据库事务')

    def test_diversify_caps_repeats_per_section(self):
        from backend.course_pack import retrieval
        from backend.knowledge_core.models import KnowledgeChunk, RetrievedChunk

        def item(order, title):
            chunk = KnowledgeChunk(id=str(order), filename='x', title=title, content='c',
                                   chapter=title, order=order)
            return RetrievedChunk(chunk=chunk, score=10.0 - order)

        items = [item(0, 'A'), item(1, 'A'), item(2, 'A'),
                 item(3, 'B'), item(4, 'B'), item(5, 'B')]
        picked = retrieval._diversify(items, 4)
        titles = [entry.chunk.title for entry in picked]
        self.assertEqual(len(picked), 4)
        self.assertLessEqual(titles.count('A'), retrieval.MAX_PER_SECTION)
        self.assertLessEqual(titles.count('B'), retrieval.MAX_PER_SECTION)

    def test_diversify_keeps_top_k_for_a_single_section(self):
        from backend.course_pack import retrieval
        from backend.knowledge_core.models import KnowledgeChunk, RetrievedChunk

        items = []
        for order in range(3):
            chunk = KnowledgeChunk(id=str(order), filename='x', title='A', content='c',
                                   chapter='A', order=order)
            items.append(RetrievedChunk(chunk=chunk, score=3.0 - order))
        self.assertEqual(len(retrieval._diversify(items, 3)), 3)

    def test_chapter_ranking_favours_a_strong_single_match(self):
        from backend.course_pack import retrieval
        from backend.knowledge_core.models import KnowledgeChunk, RetrievedChunk

        def item(chapter, score, order):
            chunk = KnowledgeChunk(id=str(order), filename='x', title=chapter,
                                   content='c', chapter=chapter, order=order)
            return RetrievedChunk(chunk=chunk, score=score)

        scored = [item('强相关章节', 20.0, 0),
                  item('弱相关章节', 12.0, 1),
                  item('弱相关章节', 11.0, 2),
                  item('弱相关章节', 10.0, 3)]
        ranked = retrieval._rank_chapters(scored, 1)
        self.assertEqual(ranked[0][0], '强相关章节')

    def test_tutor_chat_uses_course_and_returns_answer(self):
        data = self.upload()
        captured = {}

        def fake_tutor(question, profile=None, diagnosis=None, quiz_summary=None,
                       chat_history=None, course_id=None, student_id=None):
            captured['course_id'] = course_id
            return {'answer': '先改指针再释放内存。',
                    'sources': [{'filename': '操作系统', 'chunk_id': '1', 'title': '删除操作'}],
                    'related_points': [], 'next_suggestions': ['复习删除操作']}

        with patch('backend.main.run_tutor_agent', side_effect=fake_tutor):
            response = self.client.post('/api/agent/tutor-chat', headers=self.headers, json={
                'question': '删除节点要注意什么？',
                'student_id': '1',
                'course_id': data['course_id'],
            })
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(captured['course_id'], data['course_id'])
        self.assertEqual(response.json()['data']['answer'], '先改指针再释放内存。')

    def test_tutor_chat_rejects_a_foreign_course(self):
        data = self.upload()
        other = self.login('student2', '222222')
        response = self.client.post('/api/agent/tutor-chat', headers=other, json={
            'question': '删除节点要注意什么？', 'student_id': '2',
            'course_id': data['course_id']})
        self.assertEqual(response.status_code, 404)

    def test_tutor_agent_retrieves_from_the_course_pack(self):
        from backend import agent
        data = self.upload()
        prompts = []

        def fake_model(prompt):
            prompts.append(prompt)
            return '回答'

        with patch.dict(os.environ, {'EDUAGENT_TUTOR_TOOLS': '0'}), \
                patch('backend.agent.call_llm', side_effect=fake_model):
            result = agent.run_tutor_agent('死锁的四个必要条件是什么',
                                           course_id=data['course_id'])

        self.assertEqual(result['answer'], '回答')
        self.assertEqual(result['sources'][0]['filename'], '操作系统')
        self.assertIn('操作系统', prompts[0])
        self.assertIn('课程设定', prompts[0])
        self.assertNotIn('二叉树遍历', ' '.join(result['next_suggestions']))

    def test_tutor_agent_legacy_path_keeps_builtin_retrieval(self):
        from backend import agent
        with patch.dict(os.environ, {'EDUAGENT_TUTOR_TOOLS': '0'}), \
                patch('backend.agent.retrieve_knowledge',
                      return_value={'context': '内置上下文', 'sources': []}) as retrieve, \
                patch('backend.agent.call_llm', return_value='回答') as model:
            agent.run_tutor_agent('复习链表')

        retrieve.assert_called_once()
        self.assertEqual(retrieve.call_args.kwargs['top_k'], agent.RAG_TOP_K)
        self.assertNotIn('课程设定', model.call_args.args[0])

    def test_course_path_uses_larger_retrieval_budget(self):
        from backend import agent
        data = self.upload()
        captured = []

        def fake_retrieve(course_id, query, **kwargs):
            captured.append(kwargs)
            return {'course_id': course_id, 'course_name': '操作系统', 'query': query,
                    'top_k': kwargs.get('top_k'), 'keywords': [], 'chapters': [],
                    'sources': [{'filename': '操作系统', 'chunk_id': '1', 'title': 't',
                                 'chapter': 'c', 'score': 1.0, 'matched_keywords': [],
                                 'preview': 'p'}],
                    'context': 'context', 'context_length': 7, 'truncated': False,
                    'total_chunks': 1, 'matched_chunks': 1}

        with patch('backend.agent.retrieve_course_knowledge', side_effect=fake_retrieve), \
                patch('backend.agent.call_llm', return_value='{}'):
            agent.run_full_agent('复习死锁', course_id=data['course_id'])

        self.assertEqual(captured[0]['top_k'], agent.COURSE_RAG_TOP_K)
        self.assertEqual(captured[0]['max_context_chars'], agent.COURSE_MAX_CONTEXT_CHARS)

    def test_legacy_path_keeps_original_retrieval_budget(self):
        from backend import agent
        captured = []

        def fake_legacy(query, **kwargs):
            captured.append(kwargs)
            return {'query': query, 'top_k': kwargs.get('top_k'), 'keywords': [],
                    'sources': [], 'context': '', 'context_length': 0,
                    'truncated': False, 'total_chunks': 0, 'matched_chunks': 0}

        with patch('backend.agent.retrieve_knowledge', side_effect=fake_legacy), \
                patch('backend.agent.call_llm', return_value='{}'):
            agent.run_full_agent('复习链表')

        self.assertEqual(captured[0]['top_k'], agent.RAG_TOP_K)
        self.assertEqual(captured[0]['max_context_chars'], agent.MAX_CONTEXT_CHARS)


    def test_stale_processing_courses_are_marked_failed(self):
        from backend.course_pack import storage
        stale = storage.create_course('1', '旧任务', 'old.md', 0, 0, status='processing')
        ready = self.upload()['course_id']

        self.assertEqual(storage.fail_stale_builds(), 1)

        status = self.client.get(f'/api/courses/{stale}/status', headers=self.headers).json()['data']
        self.assertEqual(status['status'], 'failed')
        self.assertIn('重启', status['error'])
        untouched = self.client.get(f'/api/courses/{ready}/status',
                                    headers=self.headers).json()['data']
        self.assertEqual(untouched['status'], 'ready')

    def test_async_build_returns_202_and_finishes(self):
        response = self.client.post('/api/courses', headers=self.headers, json={
            'name': '操作系统', 'filename': 'os.md', 'content': TEXTBOOK,
            'build_profile': False, 'async_build': True})
        self.assertEqual(response.status_code, 202, response.text)
        data = response.json()['data']
        self.assertEqual(data['status'], 'processing')
        self.assertEqual(data['stage'], 'parsing')

        status = self.wait_for_build(data['course_id'])
        self.assertEqual(status['status'], 'ready', status)
        self.assertEqual(status['stage'], 'ready')
        self.assertEqual(status['percent'], 100)
        self.assertGreater(status['chunk_count'], 0)
        self.assertEqual(status['profile_source'], 'fallback')

        detail = self.client.get(f"/api/courses/{data['course_id']}",
                                 headers=self.headers).json()['data']
        self.assertTrue(detail['profile']['chapters'])

    def test_async_build_records_failures(self):
        response = self.client.post('/api/courses', headers=self.headers, json={
            'name': '坏格式', 'filename': 'os.epub', 'content': TEXTBOOK,
            'async_build': True})
        self.assertEqual(response.status_code, 202, response.text)
        status = self.wait_for_build(response.json()['data']['course_id'])
        self.assertEqual(status['status'], 'failed')
        self.assertIn('仅支持', status['error'])

        listing = self.client.get('/api/courses', headers=self.headers).json()['data']
        self.assertEqual(listing[0]['status'], 'failed')

    def test_sync_build_remains_the_default(self):
        data = self.upload()
        self.assertEqual(data['status'], 'ready')
        status = self.client.get(f"/api/courses/{data['course_id']}/status",
                                 headers=self.headers).json()['data']
        self.assertEqual(status['status'], 'ready')
        self.assertEqual(status['percent'], 100)

    def test_async_build_requires_auth_and_ownership(self):
        anonymous = self.client.post('/api/courses', json={
            'name': '操作系统', 'filename': 'os.md', 'content': TEXTBOOK,
            'async_build': True})
        self.assertEqual(anonymous.status_code, 401)

        data = self.upload()
        other = self.login('student2', '222222')
        self.assertEqual(self.client.get(f"/api/courses/{data['course_id']}/status",
                                         headers=other).status_code, 404)


    def test_synonym_expansion_matches_alias_terms(self):
        from backend.course_pack import retrieval
        from backend.knowledge_core.models import KnowledgeChunk

        terms = retrieval.tokenize('移除')
        self.assertNotIn('删除', terms)
        expanded = retrieval._expand_terms('移除节点', terms)
        self.assertIn('删除', expanded)

        chunk = KnowledgeChunk(id='1', filename='x', title='删除操作',
                               content='删除节点时先保存目标节点，再释放内存。',
                               chapter='删除操作', order=0)
        chunk_terms = retrieval.tokenize(chunk.title + chunk.content)
        score, matched = retrieval._score('移除节点', expanded, chunk, chunk_terms,
                                          {'删除': 1}, 5, [])
        self.assertGreater(score, 0)
        self.assertIn('删除', matched)

    def test_low_confidence_threshold_clears_weak_sources(self):
        data = self.upload()
        body = {'query': '死锁的四个必要条件是什么', 'top_k': 3}

        normal = self.client.post(f"/api/courses/{data['course_id']}/query",
                                  headers=self.headers, json=body).json()['data']
        self.assertFalse(normal['low_confidence'])
        self.assertTrue(normal['sources'])

        with patch('backend.course_pack.retrieval.MIN_CONFIDENCE', 0.95):
            refused = self.client.post(f"/api/courses/{data['course_id']}/query",
                                       headers=self.headers, json=body).json()['data']
        self.assertTrue(refused['low_confidence'])
        self.assertEqual(refused['sources'], [])
        self.assertEqual(refused['context'], '')

    def test_short_queries_are_never_refused(self):
        data = self.upload()
        with patch('backend.course_pack.retrieval.MIN_CONFIDENCE', 0.99):
            payload = self.client.post(f"/api/courses/{data['course_id']}/query",
                                       headers=self.headers,
                                       json={'query': '死锁', 'top_k': 2}).json()['data']
        self.assertFalse(payload['low_confidence'])

    def test_pdf_reports_page_progress(self):
        from backend.course_pack import parser

        encoded = base64.b64encode(b'%PDF-1.4 fake').decode()
        calls = []

        class FakePage:
            def extract_text(self):
                return '进程调度需要保存现场并恢复上下文。' * 5

        class FakeReader:
            def __init__(self, *_args, **_kwargs):
                self.pages = [FakePage() for _ in range(25)]
                self.outline = []

            def get_destination_page_number(self, _item):
                return 0

        with patch('backend.course_pack.parser.PdfReader', FakeReader):
            parser.parse_payload('book.pdf', '', encoded,
                                 progress=lambda done, total: calls.append((done, total)))

        self.assertEqual(calls, [(10, 25), (20, 25), (25, 25)])


    def test_profile_is_isolated_per_course(self):
        from backend.profile_service import load_profile, save_profile
        data = self.upload()
        course_id = data['course_id']

        save_profile('1', {'weak_points': ['进程调度']}, course_id=course_id)
        self.assertEqual(load_profile('1', course_id)['weak_points'], ['进程调度'])
        self.assertEqual(load_profile('1'), {})

        with patch('backend.main.run_full_agent', return_value=copy.deepcopy(SNAPSHOT)):
            scoped = self.client.post('/api/agent/full-generate', headers=self.headers,
                                      json={'student_id': '1', 'message': '复习死锁',
                                            'course_id': course_id})
        self.assertEqual(scoped.status_code, 200, scoped.text)
        scoped_profile = load_profile('1', course_id)
        self.assertEqual(scoped_profile['weak_points'], ['死锁'])
        self.assertEqual(scoped_profile['learning_goal'], '复习')
        self.assertEqual(load_profile('1'), {})

        with patch('backend.main.run_full_agent', return_value=copy.deepcopy(SNAPSHOT)):
            legacy = self.client.post('/api/agent/full-generate', headers=self.headers,
                                      json={'student_id': '1', 'message': '复习链表'})
        self.assertEqual(legacy.status_code, 200, legacy.text)
        self.assertEqual(load_profile('1')['learning_goal'], '复习')
        self.assertEqual(load_profile('1', course_id)['weak_points'], ['死锁'])

    def test_daily_learning_follows_the_selected_course(self):
        from backend.daily_learning import daily_learning
        from backend.plan_service import save_learning_plan
        data = self.upload()
        course_id = data['course_id']
        course_plan = save_learning_plan(
            '1', '课程方案', {'profile': {}, 'resources': {'quiz': {'questions': []}}},
            course_id=course_id)
        legacy_plan = save_learning_plan(
            '1', '内置方案', {'profile': {}, 'resources': {'quiz': {'questions': []}}})
        course = dict(self.storage.load_profile(course_id), course_id=course_id)
        self.assertIsNotNone(course)
        self.assertFalse(course.get('supports_animation'))

        def hub_for(plan_id):
            return {'wrong': [{'attempt_id': 1, 'index': 0, 'plan_id': plan_id,
                               'practice': None, 'answer': {'knowledge_point': '链表插入'}}],
                    'review_queue': [], 'sessions': []}

        scoped = daily_learning('1', hub_for(course_plan), rebuild=True, course=course)
        kinds = [task['kind'] for task in scoped['tasks']]
        self.assertIn('explain', kinds)
        self.assertNotIn('animation', kinds)
        self.assertNotIn('programming', kinds)

        # 内置课程的错题不会串进上传课程的任务里。
        course_only = daily_learning('1', hub_for(legacy_plan), rebuild=True, course=course)
        self.assertNotIn('explain', [task['kind'] for task in course_only['tasks']])

        legacy = daily_learning('1', hub_for(legacy_plan), rebuild=True)
        legacy_kinds = [task['kind'] for task in legacy['tasks']]
        self.assertIn('explain', legacy_kinds)
        self.assertIn('animation', legacy_kinds)

    def test_daily_learning_skips_coding_when_course_forbids_it(self):
        from backend.daily_learning import daily_learning
        data = self.upload()
        course = dict(self.storage.load_profile(data['course_id']), supports_programming=False)
        hub = {'wrong': [], 'review_queue': [], 'sessions': []}

        result = daily_learning('1', hub, rebuild=True, course=course)
        self.assertNotIn('programming', [task['kind'] for task in result['tasks']])


if __name__ == '__main__':
    unittest.main()
