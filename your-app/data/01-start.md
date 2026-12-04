# WindowsでのPython・FastAPI起動ノート

## 仮想環境
対象はWindows PowerShell。リポジトリのルートはrequirements-dev.txtとsession07フォルダがある場所です。
既に.venvがある場合は、ルートで .\.venv\Scripts\Activate.ps1 を実行します。
有効化できない場合も、ルートから .\.venv\Scripts\python.exe を指定すれば、その仮想環境のPythonを使えます。実行ポリシーをむやみに変更せず、まずこの方法を試します。
仮想環境がまだない場合は python -m venv .venv で作成し、.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt で教材の依存パッケージを入れます。
現在使っているPythonは python -c "import sys; print(sys.executable)" で確認できます。

## 演習フォルダと起動
第7回を起動する例です。既に別のサーバーが動いていれば、そのターミナルでCtrl+Cを押して止めます。
リポジトリのルートで .\.venv\Scripts\Activate.ps1 → cd session07\exercise → python init_db.py → python main.py の順に実行します。ブラウザで http://localhost:8000 を開きます。
第7回の意味検索も使う場合は、init_db.pyの後に python build_index.py を実行します。
この学習サポートは、ルートから .\.venv\Scripts\python.exe your-app\init_db.py → .\.venv\Scripts\python.exe your-app\main.py で起動できます。現在の最小版はキーワード検索のみです。
cdは現在の場所からの相対移動です。既にsession07\exerciseにいる状態で、もう一度cd session07\exerciseを実行しません。迷ったらルートで新しいターミナルを開きます。
