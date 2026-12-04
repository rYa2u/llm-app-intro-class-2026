// HTMLのidと対応させる。フレームワークは使わない。
const form = document.getElementById('question-form');
const button = document.getElementById('send-button');
const statusText = document.getElementById('status');

async function loadConfig() {
  try {
    const response = await fetch('/api/config');
    if (!response.ok) throw new Error('設定の取得に失敗しました。');
    const data = await response.json();
    if (data.demo_mode) {
      document.getElementById('mode-status').textContent = '無料モード：PC内のノートを検索して抜粋を表示します。外部APIは呼びません。';
    } else {
      document.getElementById('mode-status').textContent = 'APIモード：質問と参照資料を外部APIへ送信します。';
    }
  } catch (error) {
    document.getElementById('mode-status').textContent = error.message;
  }
}

function renderSources(sources) {
  const list = document.getElementById('sources');
  list.replaceChildren();
  for (const source of sources) {
    const item = document.createElement('li');
    const title = document.createElement('strong');
    title.textContent = '[資料' + source.id + '] ' + source.title + ' / ' + source.heading;
    const body = document.createElement('p');
    body.textContent = source.body;
    const filename = document.createElement('small');
    filename.textContent = '原本: data/' + source.source;
    if (source.score !== undefined) filename.textContent += ' / 検索スコア: ' + source.score.toFixed(3);
    item.appendChild(title);
    item.appendChild(body);
    item.appendChild(filename);
    list.appendChild(item);
  }
}

async function askQuestion(event) {
  event.preventDefault();
  const question = document.getElementById('question').value.trim();
  if (!question) {
    statusText.textContent = '質問を入力してください。';
    return;
  }
  button.disabled = true;
  statusText.textContent = '調べています…';
  document.getElementById('answer').textContent = '';
  renderSources([]);
  document.getElementById('debug').textContent = '';
  try {
    // BEGIN EXERCISE fetch
    const response = await fetch('/api/ask', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({
        question: question,
        mode: 'keyword',
        search_text: document.getElementById('search-text').value,
        top_k: Number(document.getElementById('top-k').value)
      })
    });
    // END EXERCISE fetch
    const data = await response.json();
    if (!response.ok) {
      let message = '入力内容を確認してください。';
      if (typeof data.detail === 'string') message = data.detail;
      throw new Error(message);
    }
    // LLMの出力も信頼せず、HTMLとして実行しない。
    document.getElementById('answer').textContent = data.answer;
    renderSources(data.sources);
    document.getElementById('debug').textContent = JSON.stringify({
      context: data.context,
      input_tokens: data.input_tokens,
      output_tokens: data.output_tokens
    }, null, 2);
    statusText.textContent = '完了 / ' + data.seconds + '秒 / 参照ノート ' + data.sources.length + '件';
  } catch (error) {
    statusText.textContent = error instanceof TypeError ? '通信できませんでした。サーバーが起動しているか確認して、もう一度試してください。' : error.message;
  } finally {
    button.disabled = false;
  }
}

form.addEventListener('submit', askQuestion);
for (const example of document.querySelectorAll('.example')) {
  example.addEventListener('click', () => {
    document.getElementById('question').value = example.dataset.question;
    document.getElementById('search-text').value = example.dataset.search;
    document.getElementById('question').focus();
    statusText.textContent = '質問と検索語を入力しました。「ノートを調べる」で検索できます。';
  });
}
loadConfig();
