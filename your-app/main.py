"""Python・FastAPIのつまずき案内。実行: python main.py"""
import threading
import time
from typing import Literal
import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from openai import APIError, APITimeoutError, RateLimitError
from settings import BASE_DIR, DATABASE, DEMO_MODE
from llm import ask_with_context, build_context
from knowledge import init_documents, search_keyword

# DBが無い初回だけ資料を登録。更新はサーバーを止めてinit_db.pyを実行する。
if not DATABASE.exists():
    init_documents()

app = FastAPI(title='Python・FastAPI つまずき案内')


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    mode: Literal['keyword'] = 'keyword'
    search_text: str = Field(default='', max_length=100)
    top_k: int = Field(default=3, ge=1, le=5)


# BEGIN STAGE 8
# 1プロセスの教材用の上限。全利用者で共有し、再起動するとリセットされる。
request_times = []
request_count = 0
limit_lock = threading.Lock()


def check_limit():
    global request_count
    now = time.monotonic()
    with limit_lock:
        while request_times and request_times[0] < now - 60:
            request_times.pop(0)
        if len(request_times) >= 10 or request_count >= 100:
            raise HTTPException(status_code=429, detail='教材用の利用上限に達しました。講師に相談してください。')
        request_times.append(now)
        request_count += 1
# END STAGE 8


@app.get('/api/config')
def config():
    return {'demo_mode': DEMO_MODE}


@app.post('/api/ask')
def ask(request: Question):
    question = request.question.strip()
    if not question:
        raise HTTPException(status_code=422, detail='質問を入力してください。')
    check_limit()
    started = time.monotonic()
    chunks = []
    try:
        if not request.search_text.strip():
            raise ValueError('検索語を空白区切りで入力してください。例: 仮想環境 PowerShell')
        chunks = search_keyword(request.search_text, request.top_k)
        result = ask_with_context(question, chunks)
    except NotImplementedError as error:
        raise HTTPException(status_code=501, detail=str(error)) from None
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from None
    except APITimeoutError:
        raise HTTPException(status_code=504, detail='APIの応答が遅れています。時間をおいて試してください。') from None
    except RateLimitError:
        raise HTTPException(status_code=429, detail='APIの利用制限です。利用枠を確認してください。') from None
    except APIError:
        # 例外全文には内部情報が含まれる場合があるため画面へ返さない。
        raise HTTPException(status_code=502, detail='API呼び出しに失敗しました。キー・モデル・利用枠を確認してください。') from None
    result['sources'] = chunks
    result['context'] = build_context(chunks)
    result['seconds'] = round(time.monotonic() - started, 2)
    result['demo_mode'] = DEMO_MODE
    return result


# APIの定義の後に置く。アプリ全体や.envは公開しない。
app.mount('/', StaticFiles(directory=BASE_DIR / 'static', html=True), name='static')

if __name__ == '__main__':
    uvicorn.run(app, host='0.0.0.0', port=8000)
