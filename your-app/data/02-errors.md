# Python・FastAPIのエラー対処ノート

## ModuleNotFoundError
ModuleNotFoundError: No module named 'uvicorn' などは、使用中のPythonでそのパッケージを読み込めない状態です。uvicornがない場合も、最初に仮想環境と使用中のPythonを確認します。
ルートで .\.venv\Scripts\python.exe -c "import sys; print(sys.executable)" を実行します。仮想環境がなければ作成し、ルートで .\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt を実行します。
その後、同じPythonで .\.venv\Scripts\python.exe your-app\main.py を実行します。別のPythonにインストールしても、起動に使うPythonからは読めないことがあります。
「必要な部品がない」だけでは原因を断定できません。秘密情報を除いたエラー名と実行した場所を確認します。

## ポート使用中
8000番ポートが使用中、address already in use、WinError 10048などが出たら、別の授業サーバーが動いていないか確認します。
そのサーバーを動かしているターミナルでCtrl+Cを押し、停止してから目的のアプリを起動し直します。関係のないプロセスをむやみに終了しません。
複数の演習アプリが同じ8000番を使うため、前の回の画面が開く場合も起動元のフォルダを確認します。

## 変更の反映
Pythonコードや.envを変えた場合は、対象アプリのサーバーをCtrl+Cで止めて再起動します。HTML・CSS・JavaScriptを変えた場合はブラウザを再読み込みします。
.envは起動するアプリと同じフォルダのものを使います。session04の.envはyour-appには自動で引き継がれません。OSの環境変数は.envより優先されます。
設定が反映されないときも、APIキーの値や.env全体を画面や質問に貼り付けません。キーが設定済みかと、対象フォルダを確認します。
