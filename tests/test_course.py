"""外部APIを呼ばずに、コピーの起動・境界・通信形式を検証する。"""
import importlib
import json
from pathlib import Path
import shutil
import sys
from types import SimpleNamespace
import pytest
from fastapi.testclient import TestClient
from openai import OpenAI
import httpx

ROOT = Path(__file__).resolve().parents[1]
MODULES = ['settings', 'main', 'llm', 'knowledge', 'embeddings', 'assignment_tools']


@pytest.fixture
def load_app(tmp_path, monkeypatch):
    monkeypatch.setenv('DEMO_MODE', 'true')
    monkeypatch.setenv('FREE_MODE', 'true')
    def load(relative):
        for name in MODULES:
            sys.modules.pop(name, None)
        destination = tmp_path / relative.replace('/', '-')
        shutil.copytree(ROOT / relative, destination,
                        ignore=shutil.ignore_patterns('*.db', '*.db-*', '__pycache__', '.env'))
        monkeypatch.syspath_prepend(str(destination))
        return importlib.import_module('main'), destination
    yield load
    for name in MODULES:
        sys.modules.pop(name, None)


@pytest.mark.parametrize('relative,stage', [('sample-app',8),
                                         ('session05/exercise',5),
                                         ('session06/exercise',6),
                                         ('session07/exercise',7)] +
                         [(f'session{i:02}/solution',i) for i in [1,3,4,5,6,7,8]])
def test_each_complete_app(load_app, relative, stage):
    main, directory = load_app(relative)
    if stage == 1: stage = 8
    client = TestClient(main.app)
    assert client.get('/').status_code == 200
    assert client.get('/api/config').json() == {'demo_mode': True}
    assert client.get('/.env').status_code == 404
    assert client.get('/classroom.db').status_code == 404
    modes = ['plain']
    if stage >= 4: modes.append('context')
    if stage >= 5: modes.append('keyword')
    if stage >= 6:
        embeddings = importlib.import_module('embeddings')
        assert embeddings.build_embeddings() == 10
        modes.append('vector')
    if stage >= 7: modes.append('tools')
    for mode in modes:
        response = client.post('/api/ask', json={
            'question':'SQLiteに保存するには？', 'mode':mode, 'search_text':'SQLite 保存'})
        assert response.status_code == 200, response.text
        assert response.json()['answer']
    for question in ['', '   ', 'x'*501]:
        assert client.post('/api/ask',json={'question':question,'mode':'plain'}).status_code == 422
    assert client.post('/api/ask',json={'question':'a','mode':'unknown'}).status_code == 422
    assert client.post('/api/ask',json={'question':'a','top_k':100}).status_code == 422


def test_search_rebuild_and_tools(load_app):
    main, directory = load_app('sample-app')
    knowledge = importlib.import_module('knowledge')
    vectors = importlib.import_module('embeddings')
    functions = importlib.import_module('assignment_tools')
    assert len(knowledge.all_chunks()) == 10
    assert knowledge.search_keyword('zzzz-no-match', 3) == []
    found = knowledge.search_keyword('SQLite 保存', 3)
    assert found[0]['score'] == 2
    assert len(found) <= 3
    assert vectors.cosine_similarity([1,0],[1,0]) == 1
    assert vectors.cosine_similarity([1,0],[0,1]) == 0
    assert vectors.cosine_similarity([0,0],[1,0]) == 0
    vectors.build_embeddings()
    assert vectors.search_vector('SQLite 保存', 3)
    knowledge.init_documents()
    with pytest.raises(ValueError, match='ベクトル'):
        vectors.search_vector('SQLite',3)
    assert len(functions.get_assignments('pending')) == 2
    assert len(functions.get_assignments('done')) == 1
    assert len(functions.get_assignments('all')) == 3
    for name,args in [('delete_all','{}'), ('get_assignments','{"status":"bad"}'),
                      ('get_assignments','{"status":"all","sql":"DROP TABLE"}'),
                      ('get_assignments','[]')]:
        with pytest.raises(ValueError): functions.execute_tool(name,args)
    (directory/'data/03-api.md').unlink()
    knowledge.init_documents()
    assert len(knowledge.all_chunks()) == 7


def test_rate_limit(load_app):
    main, _ = load_app('sample-app')
    client = TestClient(main.app)
    for i in range(10):
        assert client.post('/api/ask',json={'question':'a','mode':'plain'}).status_code == 200
    assert client.post('/api/ask',json={'question':'a','mode':'plain'}).status_code == 429
    main.request_times.clear()
    main.request_count = 100
    assert client.post('/api/ask',json={'question':'a','mode':'plain'}).status_code == 429


@pytest.mark.parametrize('stage,mode',[(8,'plain')])
def test_exercises_fail_explicitly_until_completed(load_app, stage, mode):
    main, _ = load_app(f'session{stage:02}/exercise')
    response = TestClient(main.app).post('/api/ask',json={
        'question':'SQLite 保存','mode':mode,'search_text':'SQLite 保存'})
    assert response.status_code == 501
    assert 'TODO' in response.json()['detail']


@pytest.mark.parametrize('top_k,expected_ids', [(1,[2]), (3,[2,3,8]), (5,[2,3,8])])
def test_session05_keyword_results(load_app, top_k, expected_ids):
    main, _ = load_app('session05/exercise')
    client = TestClient(main.app)
    response = client.post('/api/ask', json={
        'question':'SQLiteにデータを保存するには？', 'mode':'keyword',
        'search_text':'SQLite 保存', 'top_k':top_k})
    assert response.status_code == 200
    sources = response.json()['sources']
    assert [chunk['id'] for chunk in sources] == expected_ids
    assert [chunk['score'] for chunk in sources] == [2,2,1][:top_k]


def test_session05_no_match_skips_generation(load_app, monkeypatch):
    main, _ = load_app('session05/exercise')
    llm = importlib.import_module('llm')
    monkeypatch.setattr(llm, 'DEMO_MODE', False)
    def unexpected_client():
        pytest.fail('検索結果0件ではLLMを呼び出さない')
    monkeypatch.setattr(llm, 'make_client', unexpected_client)
    response = TestClient(main.app).post('/api/ask', json={
        'question':'SQLiteに保存するには？', 'mode':'keyword',
        'search_text':'zzzz-no-match'})
    assert response.status_code == 200
    assert response.json()['sources'] == []
    assert response.json()['answer'] == '参照できる資料が見つかりません。検索語を変えてください。'


@pytest.mark.parametrize('a,b,expected', [
    ([1,0],[1,0],1),
    ([1,0],[0,1],0),
    ([1,0],[-1,0],-1),
    ([1,2],[3,6],1),
    ([1,1],[1,0],2 ** -0.5),
    ([0,0],[1,0],0),
    ([1,0],[0,0],0),
])
def test_session06_cosine_similarity(load_app, a, b, expected):
    load_app('session06/exercise')
    vectors = importlib.import_module('embeddings')
    assert vectors.cosine_similarity(a, b) == pytest.approx(expected)


def test_session06_vector_lifecycle(load_app, monkeypatch):
    main, _ = load_app('session06/exercise')
    vectors = importlib.import_module('embeddings')
    knowledge = importlib.import_module('knowledge')
    client = TestClient(main.app)
    payload = {'question':'SQLiteに保存するには？', 'mode':'vector', 'top_k':3}
    with pytest.raises(ValueError, match='長さ'):
        vectors.cosine_similarity([1], [1,0])
    assert client.post('/api/ask', json=payload).status_code == 400
    assert vectors.build_embeddings() == 10
    response = client.post('/api/ask', json=payload)
    assert response.status_code == 200
    sources = response.json()['sources']
    assert len(sources) == 3
    assert sources[0]['source'] == '01-web.md'
    assert sources[0]['heading'] == 'SQLiteと永続化'
    assert [c['score'] for c in sources] == sorted(
        [c['score'] for c in sources], reverse=True)
    assert vectors.search_vector('zzzz-no-match', 3) == []
    with monkeypatch.context() as patch:
        patch.setattr(vectors, 'DEMO_MODE', False)
        def unexpected_client():
            pytest.fail('異なるモデルのベクトルで検索を続けない')
        patch.setattr(vectors, 'make_client', unexpected_client)
        assert client.post('/api/ask', json=payload).status_code == 400
    knowledge.init_documents()
    assert client.post('/api/ask', json=payload).status_code == 400
    vectors.build_embeddings()
    assert client.post('/api/ask', json=payload).status_code == 200


@pytest.mark.parametrize('status,expected_ids', [
    ('pending',[2,3]), ('done',[1]), ('all',[1,2,3])])
def test_session07_assignments(load_app, status, expected_ids):
    load_app('session07/exercise')
    functions = importlib.import_module('assignment_tools')
    rows = functions.execute_tool('get_assignments', json.dumps({'status':status}))
    assert [row['id'] for row in rows] == expected_ids
    if status != 'all':
        assert all(row['status'] == status for row in rows)


@pytest.mark.parametrize('name,arguments', [
    ('delete_all','{}'),
    ('get_assignments','{"status":"unknown"}'),
    ('get_assignments','{"status":"all","sql":"DROP TABLE assignments"}'),
    ('get_assignments','[]'),
    ('get_assignments','{}'),
    ('get_assignments','{"status":1}'),
    ('get_assignments','{"status":null}'),
    ('get_assignments','{"status":"pending\' OR 1=1 --"}'),
    ('get_assignments','not-json'),
])
def test_session07_rejects_invalid_tools(load_app, name, arguments):
    load_app('session07/exercise')
    functions = importlib.import_module('assignment_tools')
    before = functions.get_assignments('all')
    with pytest.raises(ValueError):
        functions.execute_tool(name, arguments)
    assert functions.get_assignments('all') == before


def test_session07_demo_uses_fixed_pending(load_app):
    main, _ = load_app('session07/exercise')
    client = TestClient(main.app)
    for question in ['未提出の課題を教えて', '提出済みの課題は？', 'すべての課題を一覧にして']:
        response = client.post('/api/ask', json={'question':question, 'mode':'tools'})
        assert response.status_code == 200
        assert [row['id'] for row in response.json()['tool_results']] == [2,3]
        assert response.json()['sources'] == []


def response_json(output, response_id='resp_test'):
    return {'id':response_id,'object':'response','created_at':0,'model':'gpt-6-luna',
            'status':'completed','output':output,
            'usage':{'input_tokens':12,'output_tokens':6,'total_tokens':18},
            'parallel_tool_calls':False,'tool_choice':'auto','tools':[]}


def message(text):
    return {'type':'message','id':'msg_test','role':'assistant','status':'completed',
            'content':[{'type':'output_text','text':text,'annotations':[]}]}


@pytest.mark.parametrize('relative', ['sample-app', 'session07/exercise'])
def test_real_sdk_request_and_function_roundtrip(load_app, monkeypatch, relative):
    main, _ = load_app(relative)
    llm = importlib.import_module('llm')
    funcs = importlib.import_module('assignment_tools')
    monkeypatch.setattr(llm,'DEMO_MODE',False)
    monkeypatch.setattr(funcs,'DEMO_MODE',False)
    requests = []
    def handle(request):
        body = json.loads(request.content)
        requests.append(body)
        assert body['model'] == 'gpt-6-luna'
        assert body['reasoning'] == {'effort':'none'}
        assert body['store'] is False
        if 'tools' in body:
            output = [{'type':'function_call','id':'fc_test','call_id':'call_test',
                       'name':'get_assignments','arguments':'{"status":"pending"}'}]
        else:
            output = [message('確認した回答')]
        return httpx.Response(200,json=response_json(output))
    sdk = OpenAI(api_key='test-only',http_client=httpx.Client(transport=httpx.MockTransport(handle)))
    monkeypatch.setattr(llm,'make_client',lambda:sdk)
    monkeypatch.setattr(funcs,'make_client',lambda:sdk)
    assert llm.ask_plain('質問')['answer'] == '確認した回答'
    result = funcs.ask_assignments('未提出は？')
    assert result['input_tokens'] == 24
    assert result['output_tokens'] == 12
    final_input = requests[-1]['input']
    result_item = final_input[-1]
    assert result_item['call_id'] == 'call_test'
    assert len(json.loads(result_item['output'])) == 2
    assert 'tools' not in requests[-1]


def test_api_errors_and_incomplete(load_app, monkeypatch):
    main, _ = load_app('sample-app')
    llm = importlib.import_module('llm')
    with pytest.raises(ValueError):
        llm.response_result(SimpleNamespace(status='incomplete',output_text='途中'))
    monkeypatch.setattr(llm, 'DEMO_MODE', False)
    monkeypatch.delenv('OPENAI_API_KEY', raising=False)
    assert TestClient(main.app).post('/api/ask',json={'question':'a','mode':'plain'}).status_code == 400
    from openai import APITimeoutError
    def fail(question):
        raise APITimeoutError(request=httpx.Request('POST','https://example.test'))
    monkeypatch.setattr(main,'ask_plain',fail)
    result = TestClient(main.app).post('/api/ask',json={'question':'a','mode':'plain'})
    assert result.status_code == 504
    assert 'example.test' not in result.text


@pytest.mark.parametrize('case', json.loads(
    (ROOT / 'your-app/evaluation-cases.json').read_text(encoding='utf-8')),
    ids=lambda case: f"Q{case['id']}")
def test_study_support_questions(load_app, case):
    main, _ = load_app('your-app')
    response = TestClient(main.app).post('/api/ask', json={
        'question':case['question'], 'search_text':case['search_text'], 'top_k':3})
    assert response.status_code == 200
    data = response.json()
    assert set(case['expected_headings']) <= {c['heading'] for c in data['sources']}
    assert data['answer']
    if case.get('expect_no_sources'):
        assert data['sources'] == []
        assert data['input_tokens'] == data['output_tokens'] == 0


@pytest.mark.parametrize('mode', ['plain', 'context', 'vector', 'tools'])
def test_study_support_only_keyword(load_app, mode):
    main, _ = load_app('your-app')
    response = TestClient(main.app).post('/api/ask', json={
        'question':'仮想環境を使いたい', 'search_text':'仮想環境', 'mode':mode})
    assert response.status_code == 422


def test_study_support_boundaries(load_app, monkeypatch):
    main, _ = load_app('your-app')
    client = TestClient(main.app)
    assert 'つまずき案内' in client.get('/').text
    for path in ['/.env', '/classroom.db', '/settings.py', '/data/01-start.md']:
        assert client.get(path).status_code == 404
    for payload in [{'question':' '}, {'question':'a'*501}, {'question':'a','top_k':6}]:
        assert client.post('/api/ask', json=payload).status_code == 422
    assert client.post('/api/ask', json={'question':'a','search_text':' '}).status_code == 400
    llm = importlib.import_module('llm')
    monkeypatch.setattr(llm, 'DEMO_MODE', False)
    def unexpected_client():
        pytest.fail('検索0件では外部APIを呼ばない')
    monkeypatch.setattr(llm, 'make_client', unexpected_client)
    assert client.post('/api/ask', json={'question':'a','search_text':'zzzz-no-match'}).status_code == 200


def test_study_support_limits(load_app, monkeypatch):
    main, _ = load_app('your-app')
    client = TestClient(main.app)
    monkeypatch.setattr(main.time, 'monotonic', lambda:1000.0)
    payload = {'question':'仮想環境を使いたい', 'search_text':'仮想環境'}
    for _ in range(10):
        assert client.post('/api/ask', json=payload).status_code == 200
    assert client.post('/api/ask', json=payload).status_code == 429
    monkeypatch.setattr(main.time, 'monotonic', lambda:1061.0)
    assert client.post('/api/ask', json=payload).status_code == 200
    main.request_count = 100
    assert client.post('/api/ask', json=payload).status_code == 429


def test_study_support_api_timeout(load_app, monkeypatch):
    main, _ = load_app('your-app')
    from openai import APITimeoutError
    def fail(question, chunks):
        raise APITimeoutError(request=httpx.Request('POST','https://example.test'))
    monkeypatch.setattr(main,'ask_with_context',fail)
    response = TestClient(main.app).post('/api/ask', json={
        'question':'仮想環境を使いたい', 'search_text':'仮想環境'})
    assert response.status_code == 504
    assert 'example.test' not in response.text


def test_study_support_free_mode_cannot_enable_api(load_app, monkeypatch):
    load_app('your-app')
    monkeypatch.setenv('DEMO_MODE', 'false')
    settings = importlib.reload(importlib.import_module('settings'))
    assert settings.FREE_MODE is True
    assert settings.DEMO_MODE is True
    llm = importlib.import_module('llm')
    with pytest.raises(ValueError, match='無料モード'):
        llm.make_client()


def test_study_support_evaluator_rejects_api(load_app, monkeypatch):
    _, directory = load_app('your-app')
    import runpy
    monkeypatch.setattr(sys, 'argv', ['evaluate.py', '--api'])
    with pytest.raises(SystemExit) as error:
        runpy.run_path(str(directory / 'evaluate.py'), run_name='__main__')
    assert error.value.code == 2


def test_study_support_api_answer_with_mock_sdk(load_app, monkeypatch):
    main, _ = load_app('your-app')
    llm = importlib.import_module('llm')
    monkeypatch.setattr(llm, 'DEMO_MODE', False)
    monkeypatch.setattr(main, 'DEMO_MODE', False)
    requests = []
    def handle(request):
        body = json.loads(request.content)
        requests.append(body)
        assert 'ModuleNotFoundError' in body['input']
        assert '参考資料' in body['input']
        assert body['store'] is False
        return httpx.Response(200, json=response_json([
            message('使用中のPythonと仮想環境を確認してください。[資料3]')]))
    sdk = OpenAI(api_key='test-only', http_client=httpx.Client(transport=httpx.MockTransport(handle)))
    monkeypatch.setattr(llm, 'make_client', lambda:sdk)
    response = TestClient(main.app).post('/api/ask', json={
        'question':'ModuleNotFoundErrorが出たら？', 'search_text':'ModuleNotFoundError'})
    assert response.status_code == 200
    assert '[資料3]' in response.json()['answer']
    assert response.json()['demo_mode'] is False
    assert len(requests) == 1
