"""通常は無料の検索評価。--apiを明示した場合だけAPIで評価する。"""
import argparse
import json
import os
from pathlib import Path
import tempfile
from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--api', action='store_true', help='外部APIへ質問と資料を送信する')
    parser.add_argument('--env-file', type=Path, help='既存の設定をこのプロセスだけで読む')
    parser.add_argument('--limit', type=int, choices=range(1, 11), default=10,
                        help='試す質問数（1〜10）。少数の確認用')
    args = parser.parse_args()
    if args.env_file:
        load_dotenv(args.env_file)
    os.environ['DEMO_MODE'] = 'false' if args.api else 'true'
    import settings
    if args.api and settings.FREE_MODE:
        parser.error('無料モードのため--apiは使用できません。FREE_MODE=falseの設定が必要です。')
    if args.api and not os.getenv('OPENAI_API_KEY'):
        raise SystemExit('環境変数か--env-fileでAPIキーを設定してください。キーは表示しません。')
    from fastapi.testclient import TestClient
    all_cases = json.loads((settings.BASE_DIR / 'evaluation-cases.json').read_text(encoding='utf-8'))
    cases = all_cases[:args.limit]
    results = []
    with tempfile.TemporaryDirectory() as temporary:
        # 資料のスナップショットから評価し、利用中のDBは変更しない。
        settings.DATABASE = Path(temporary) / 'evaluation.db'
        import main as application
        from knowledge import search_keyword
        client = TestClient(application.app)
        for case in cases:
            response = client.post('/api/ask', json={
                'question': case['question'], 'search_text': case['search_text'], 'top_k': 3})
            result = response.json()
            headings = {chunk['heading'] for chunk in result.get('sources', [])}
            retrieval_ok = response.is_success and set(case['expected_headings']) <= headings
            if case.get('expect_no_sources'):
                retrieval_ok = retrieval_ok and not result.get('sources')
            results.append({**case, 'http_status': response.status_code,
                            'retrieval_ok': retrieval_ok, 'result': result})
            print(f"Q{case['id']}: HTTP {response.status_code}, retrieval={retrieval_ok}", flush=True)
            if response.status_code >= 500:
                break
        improvement = {
            'question': all_cases[7]['question'],
            'changed': '検索語のみ',
            'before': {'search_text': all_cases[7]['search_text'], 'sources': search_keyword(all_cases[7]['search_text'], 3)},
            'after': {'search_text': 'ModuleNotFoundError', 'sources': search_keyword('ModuleNotFoundError', 3)},
        }
    report = {
        'date': datetime.now(timezone(timedelta(hours=9))).isoformat(),
        'mode': 'api' if args.api else 'demo', 'model': settings.MODEL if args.api else None,
        'top_k': 3, 'results': results, 'improvement': improvement,
        'note': 'retrieval_okは検索根拠の確認。回答の正確さは本文と照合して別途評価する。',
    }
    output = settings.BASE_DIR / ('evaluation-api.json' if args.api else 'evaluation-demo.json')
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'保存先: {output.name}', flush=True)
    if len(results) != len(cases) or not all(r['retrieval_ok'] for r in results):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
