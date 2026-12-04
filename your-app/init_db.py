"""data/ の追加・変更・削除をDBに反映。サーバーを止めて実行する。"""
from knowledge import init_documents

if __name__ == '__main__':
    count = init_documents()
    print(f'{count}個の学習ノート断片を登録しました。キーワード検索の準備ができました。')
