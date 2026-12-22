<p align="center">
  <img src="readme-logo.png" alt="usage ロゴ" width="128">
</p>

# usage

### Claude Code、Codex、Antigravity、Grok CLI、Muse Codeのクォータを、いつでも画面に。

`usage` は5時間と週ごとの上限を macOS のメニューバーや Windows のシステムトレイに表示し、上限が近づくと赤で知らせます。長いリファクタリングの途中で上限に達して残量不足に気づくのは、痛いものです。これなら事前に把握できます。コマンドを実行する必要も、ページを開く必要もありません。

[繁體中文](README.zh-TW.md) · [简体中文](README.zh-CN.md) · [English](../README.md) · 日本語 · [한국어](README.ko.md) &nbsp;|&nbsp; [Discussions](https://github.com/aqua5230/usage/discussions) &nbsp;|&nbsp; [公式サイト](https://getusage.app/) &nbsp;|&nbsp; [ブログ（英語）](https://getusage.app/blog/)

[インストール](#インストール) · [機能](#主な機能) · [サイドペイン](#claude-code-サイドペイン) · [テーマ](#テーマギャラリー) · [比較](#比較) · [プライバシー](#プライバシーとデータソース) · [トラブルシューティング](#トラブルシューティング)

[![GitHub stars](https://img.shields.io/github/stars/aqua5230/usage?style=flat)](https://github.com/aqua5230/usage/stargazers)
[![CI](https://github.com/aqua5230/usage/actions/workflows/check.yml/badge.svg)](https://github.com/aqua5230/usage/actions/workflows/check.yml)
[![最新リリース](https://img.shields.io/github/v/release/aqua5230/usage)](https://github.com/aqua5230/usage/releases/latest)
[![PyPI](https://img.shields.io/pypi/v/usage-cli)](https://pypi.org/project/usage-cli/)
[![Python](https://img.shields.io/badge/python-3.13-blue.svg)](https://www.python.org/)
[![プラットフォーム](https://img.shields.io/badge/platform-macOS%20%7C%20Windows-lightgrey.svg)](https://github.com/aqua5230/usage/releases/latest)
[![ライセンス：AGPL-3.0](https://img.shields.io/badge/license-AGPL--3.0-blue.svg)](../LICENSE)
[![OpenSSF ベストプラクティス](https://www.bestpractices.dev/projects/13538/badge)](https://www.bestpractices.dev/projects/13538)

<p align="center">
  <img src="showcase-v3.en.png" alt="usage — macOSメニューバーに固定されたClaude Code、Codex、Antigravityのクォータ" width="820">
</p>

- **すべてのクォータを一目で把握：** Claude Code、Codex、Antigravity、Muse Code のセッションおよび週間上限をリセットまでのカウントダウンとともに表示し、さらに Grok CLI の週間クレジットも確認できます。
- **マシン上の既存データを読み取り：** Claude Code、Codex、Grok CLI、Muse Code のトークンと費用はローカルログから読み取ります。Antigravity のクォータはまず CLI で確認します。取得できなければ、このコンピューターで実行中のデスクトップアプリに問い合わせます。それでも取得できなければ、CLI に保存されたサインイン情報を使って Google の公式エンドポイントに問い合わせます。どの方法でもモデルは呼び出しません。Muse のクォータはまずモデル呼び出しなしの `muse usage --json`（Muse 1.4.13 以降対応）で取得し、取得できない場合のみ空のフォルダーで `muse exec` による小さなバックグラウンドのモデル呼び出しにフォールバックします。
- **tokenが無駄になる前に警告：** Claude Code のステータスラインがコンテキストウィンドウの膨張や prompt cache の冷えを警告します。バナーで Claude や Codex の障害も表示します。
- **Claude Code 内の支援機能：** サイドペイン、一読でわかる回答、新しいセッションへの進捗引き継ぎ、クォータを意識した計画立案。すべて任意です。
- **レポートと25種類のテーマ：** token推移とコストのHTMLレポート、および選べる25種類のパネルテーマ。

## インストール

macOS 12 以降および Windows 10/11 で動作します。

### macOS（Homebrew、推奨）

```bash
brew install --cask aqua5230/usage/usage
```

`brew upgrade --cask usage` で最新の状態に保てます。直接ダウンロードしたい場合は、[最新リリース](https://github.com/aqua5230/usage/releases/latest)から `usage.app.zip` を入手し、展開して `usage.app` を Applications フォルダにドラッグしてください。

### Windows（ポータブル版）

[最新リリース](https://github.com/aqua5230/usage/releases/latest)から `usage-windows.zip` をダウンロードし、展開して `usage.exe` を実行してください。インストールは不要です。[Windows対応](#windows対応)をご覧ください。

### Linuxとターミナルのみ（uvx）

```bash
uvx usage-cli
```

インストール不要でターミナルインターフェースを開けます。uvが独自にPython 3.13を準備します。`usage` コマンドを常設したい場合は `uv tool install usage-cli` を実行してください。Linuxでは `usage setup` でClaude Codeのステータスラインもインストールされます。この方法にはメニューバーやトレイアプリは含まれません。

<details>
<summary>初回起動がmacOS GatekeeperまたはWindows SmartScreenでブロックされた場合</summary>

- **macOS 15 以降：**「システム設定」→「プライバシーとセキュリティ」を開き、下へスクロールして**「このまま開く」**をクリックします。
- **macOS 14 以前：**Finderで `usage.app` を右クリック → **「開く」** を一度実行します。
- **Windows：**SmartScreenに**「WindowsによってPCが保護されました」**が表示されたら、**「詳細情報」**→**「実行」**をクリックします。

その後、メニューバーまたはトレイのアイコンをクリックしてください。

</details>

`usage` を利用するには、Claude Code、Codex、Antigravity、Grok CLI、Muse Code のうち少なくとも1つのデータ、または実行中の Claude デスクトップアプリが必要です。

## 初回起動：ステータスラインを設定

Codexを使用したことがある場合、`usage` はその履歴を自動で取得します。Claude Codeの場合は、アプリのポップオーバーで **「ステータスラインを設定」** ボタンをクリックし、同期hookをインストールしてください。
その後、該当するツールを再起動します（macOS では Claude Code を Cmd+Q で完全に終了してから再度開き、Windows ではターミナルを再起動するか新しいセッションを開始します）。

同じボタンで、Antigravity CLI と Grok CLI がインストールされている場合はそれらのステータスラインも一緒に設定されます。インストールされていない場合は何も書き込まれません。ご自身で設定したステータスラインは事前にバックアップされ、スイッチをオフにした際に復元されます。スイッチは「⚙ 設定 → Claude Code → ステータスラインで使用量を同期」にあり、オフにすると Claude のクォータは更新されなくなります。

macOS と Windows で Codex 0.172 以降を使っている場合、このスイッチは usage を Codex のステータスラインプロバイダーにもします。Codex の下部に Claude Code と同じクォータ、セッション時間、モデル、キャッシュ、コンテキストが表示されます。Codex がプロバイダーに渡すのは1行だけなので、2行を1行にまとめています。Codex 0.174 以降は左右に分かれ、コンテキストの警告、使い切ったクォータ枠、更新のお知らせが色付きのバッジで表示されます。Codex の実験機能「Custom status line」がオンになります。Codex の `/statusline` で別のプロバイダーやデフォルトを選んだ場合、usage はその選択を変更しません。

設定が完了すると、Claude Codeウィンドウ下部に次のようなステータスラインが表示されます。

<p align="center">
  <img src="statusline.ja.gif" alt="Claude Codeのステータスライン表示（日本語）" width="900">
</p>

## 主な機能

### 画面表示

- **メニューバーモニター：** クォータが上限に近づくと赤で表示。セッション、週ごと、プロジェクトごとの詳細を見たいときはクリックしてください。macOS のメニューバーはセッション使用率が高い上位3つまでを Claude → Codex → Antigravity → Grok → Muse の順に表示し、パネルにはすべて表示します。クォータを使い切ると、メニューバーとステータスラインは回復までのカウントダウン表示に切り替わります。
- **Antigravityカード：** 既定でGeminiプールを表示します。`Gemini ⇄` タグをタップすると、GeminiプールとClaude / GPTプールを切り替えられます。カードは選択を記憶します。各プールに週ごとと5時間ごとの上限があります。Gemini 4 Argonは他のGeminiモデルと両方の上限を共有します。
- **Grok CLIカード：** Grok CLI自身のローカルデバッグログから週ごとのクレジット割合を表示。そのtoken使用量もコストやプロジェクト合計にカウントされます。
- **Muse Codeカード：** 5時間（Session）と週間クォータ、リセットまでのカウントダウンを表示します。全15種類のクォータテーマ、メニューバー表示、残量低下・使い切り・回復の任意通知に対応。Muse未インストール時は自動で非表示になります。トークンと費用は引き続き今日の費用、プロジェクト合計、レポート、CLIに反映されます。
- **障害アラート：** Claude Code、Claude API、またはCodex APIで障害やパフォーマンス低下が発生した場合、公開ステータスページから読み取ってオレンジ赤色のバナーを表示します。
- **早めのリセットと Codex の利用上限リセット：** 週間クォータが予定より早くリセットされると、その行のリセット時刻の欄に「早めにリセット · 次は…後」が 24 時間表示されます。Codex の週間使用量が 80% に達したとき、または未使用の Codex 利用上限リセットの期限まで 3 日を切ったとき、Codex の週間の行に残り回数（「利用上限リセット ×1」）が表示されます。
- **コンテキストとキャッシュの警告：** コンテキストウィンドウが膨らむ前にステータスラインが `/clear` または `/compact` を促し、prompt cache が外れた理由も表示します。
- **使わない項目を非表示：** ワンクリックでClaude Code、Codex、Grok CLI、Antigravity、Muse Codeのセクションをメニューバーとパネルから完全に隠せます。

### Claude Code 内

| 機能 | 内容 | 初期設定 · クォータ使用量 |
|---------|--------------|---------------------|
| **進捗コンシェルジュ**（メニュー名：**前回の続きから**） | 新しいセッションを開始すると、前回のリクエスト、未コミットの変更、未完了のtodoがすでにAIに引き継がれた状態で始まります。`/resume` も振り返りも不要です。 | オフ · 追加のモデル呼び出しなし |
| **わかりやすいモード (Clear Replies)** | ClaudeとCodexは、「わからない」と言われた後の書き方で最初から答えます。結論から、平易な数文で、細部は聞かれてから。どうしても使う用語には平易な説明を添えます。コード、コマンド、エラーメッセージは原文のままです。 | オフ · 追加のモデル呼び出しなし |
| **サイドペイン** | 作業のすぐ横で使用量、他の会話、バックグラウンド作業を確認。[サイドペインの紹介](#claude-code-サイドペイン)。 | オフ · 追加のモデル呼び出しなし |
| **初心者モード** | プログラミングを学び始めて、AIの回答に出てくる用語がわからない人向け。Claude Codeが答え終わると、入力欄の上に専門用語を最大3つ、それぞれ一行のやさしい説明つきで表示します。「わかった」にした用語は7日後に選択式の小テストになります。記録はパソコン内に保存され、`/terms` で見られます。5時間クォータが90%を超えると自動で一時停止します。Claude がファイルを編集したときは、変更箇所を最大4,000文字まで Haiku に送り、変更点を一つ取り上げます。 | オフ · 少量のClaudeクォータ |
| **クォータ認識モード** | クォータが少なくなると、クォータを消費する大きな作業を始める前にClaudeがそれを知らせ、小さな作業を先にやるかリセットを待つかを選ばせてくれます。会話の開始時にも、各ツールのクォータの短い概要を Claude に伝えます。 | オフ · 追加のモデル呼び出しなし |
| **5 時間タイマーを自動開始** | 5時間枠がリセットされた直後に各ツールへごく小さなメッセージを1通送信し、次のカウントをすぐに開始します。 | オフ · ごくわずかなクォータ |
| **Token浪費ヘルスチェック** | 毎日の診断でログをスキャンし、ファイルの繰り返し読み込みや冗長な出力を検出します。「show me」と言えば、AIが修正手順を案内します。 | 進捗コンシェルジュに付属 · 追加のモデル呼び出しなし |

### レポートとその他

- **HTMLレポート：** 日次・週次のtoken推移、プロジェクトランキング、コスト、およびコントリビューションヒートマップ付きのYear in Review。完全オフラインで.html、.csv、または.pngとしてエクスポートでき、プロジェクト名のマスキングも任意で可能です。Claude Code から Codex や Antigravity に作業を任せている場合は、どの会話が各ツールの週クォータをどれだけ使ったかも表示します。
- **ターミナル統合：** `usage status --json` は、Starship、tmux、または独自のスクリプトに Claude Code、Codex、Antigravity、Grok、Muse のクォータを渡します。[既製のスニペット](DEVELOPMENT.md#quota-status-for-other-tools-usage-status)。
- **AI更新日報：** Claude Code、Codex、Antigravity、Grok Build、Muse Code、GitHub CLI、そして usage 自身の変更点を毎日更新する公開[ウェブページ](https://aqua5230.github.io/ai-updates/)。5言語の平易な要約付き。
- **好みに合わせたレイアウト：** パネルは好きな場所に移動でき、クォータカードもドラッグして並べ替えられます。「⚙ 設定 → パネル切替…」を選ぶと、パネルの横に名前の一覧が開きます。名前をクリックするか上下の矢印キーを押すと、すぐにパネルが切り替わります。まだ見ていないパネルは「新着」と表示され、一覧の先頭に並びます。UIはシステム言語（繁体字中国語、簡体字中国語、英語、日本語、韓国語）に自動的に追従し、「言語」メニューから選ぶこともできます。クォータカードが4枚以上あると全カードがコンパクト表示に切り替わり、3枚以下なら通常表示のままです。
- **ぬいぐるみのなかまコレクション：** 「ぬいぐるみのなかま」テーマには 12 体の隠しなかまがいます。12 月 1 日から毎週 1 体ずつ解放され、次にパネルを開いたときに列に加わります。出会ったなかまはコレクションブックに収められます。
- **シェアカード（macOS）：** 今日の使用量や見つけた隠しなかまを画像カードにして、Threads や X に投稿したり、クリップボードにコピーしたり、「ダウンロード」に保存したりできます。使用量カードにはプロジェクト名とコストは含まれず、ワールドカップ 2026 以外のすべてのパネルで使えます。

<details>
<summary>しきい値、バージョン、詳細情報</summary>

- **コンテキストの色：** コンテキストの数値は 50% または 200K トークンで黄色、80% または 400K トークンで赤色になり、先に達した条件を使います。促しの通知は70%（埋まるのが速い場合はもっと早く）で表示され、1M のウィンドウでは 500K トークンで表示されます。Claude Code がウィンドウが埋まる前に自動圧縮する設定（1M モデルの既定は 400K）の場合、数値は 400K までは黄色のままで、圧縮位置の 80% で黄色の通知が出ます。色が変わると、ステータスラインに画像数と「ファイルとコマンド出力」の推定割合を表示します。
- **Prompt cache：** ヒット率の表示には Claude Code 2.1.251 以降が必要です。キャッシュが外れてから10分間は、ステータスラインにその理由（モデルの変更、ツールの変更、5分以上のTTL超過など）が表示されます（2.1.260 以降が必要）。古いバージョンではこれらは表示されません。
- **通知：** クォータ上限と回復についてのシステム通知を受け取ることもできます。通知するしきい値は **使用量アラート通知 → 通知のしきい値** で 50%、70%、80%、90%、95% から選べます（既定は 90%）。週間クォータが早めにリセットされたとき、未使用の Codex 利用上限リセットの期限まで 3 日を切ったときも、それぞれ 1 回通知します。
- **Antigravityカード：** 数分ごとに自動更新されます。World Cup 2026（2チームの HUD のまま）を除くすべてのテーマで表示されます。
- **障害アラート：** Antigravityは公開ステータスページがないため対象外です。
- **Token浪費ヘルスチェック：** 汚染ディレクトリや冗長なBash出力も検出します。
- **Linux：** CIがUbuntu上で `usage setup` を検証しています。
- **進捗コンシェルジュ：** キャッシュが切れるほど放置した会話を `/resume` で再開すると、次のメッセージで再送信されるトークン数を知らせ、先に `/compact` するよう勧めます。
- **初心者モード（macOS／Windows）：** UIと同じ言語で用語が入力欄の上に表示されます。4〜6を押すとその用語だけ、9を押すと3つまとめて「わかった」になります。スキップした用語は1日、3日、7日後にまた出てきます。わかった用語は7日、21日、60日後に1問の選択式クイズとして出題されます（1日最大1問まで）。間違えるとその用語はヒントに戻ります。`/terms` で用語とポイントの履歴を開けます。用語選びは Claude Code 経由で Claude Haiku に頼むため、5時間クォータが90%以上のあいだは自動で一時停止します。 Claude がファイルを編集したときは、同じリクエストで今回の変更箇所のコード（最大4,000文字）も Haiku に送り、変更点を一つ解説するか短い質問を出します。7 を押すとコードの表示を切り替えられます。そのまま読み飛ばすか、0 を押して閉じられます。
- **クォータ認識モード（macOS／Windows）：** 5時間クォータが80%、90%、95%を超えたとき、または週間クォータが95%を超えたとき、Claude Codeに残量とリセット時刻を一行で伝えます。Claude Code、Codex、Antigravity、Museを対象とし、各段階は1つの会話で一度だけ伝え、通知したクォータがリセットされたときもClaudeに一度だけ伝えます。各クォータとモデルグループは個別に扱われるため、使い切ったクォータはその上で実行される作業にのみ影響します。Claude Code／Claude API または Codex API の公式サービスの障害や復旧も Claude に伝え、各会話で状態が変わるたびに一度だけ通知します。会話の開始時にも、各ツールのクォータの短い概要を Claude に伝えます。`/login` でアカウントを切り替えると、以前の Claude Code のクォータ通知は適用されないと Claude に一度だけ伝えます。また、過去7日間に登場した新しいモデルや Antigravity モデルグループ、価格表に登録済みかどうかも、会話ごとに一度だけ Claude に伝えます。
- **5 時間タイマーを自動開始：** ClaudeはHaiku、AntigravityはGemini 4 Hydrogen Low、Codexは最も低コストなモデルを使用します。消費されるクォータはごくわずかです。Claude と Codex への送信はご自身のフックを実行せず、`claude --resume` や `codex resume` の一覧にも残りません。
- **パネル：** 他のアプリにフォーカスが移っても消えず、メニューバーアイコンをもう一度クリックするかEscapeキーを押すと閉じます。カードの並び順はクォータカードを含むすべてのテーマ（World Cup 2026 を除く）で共有され、再起動後も維持されます。
- **HTMLレポート：** 「最近の作業」セクションにはClaude Codeが直近の会話に付けた名前が並び、マスキング機能はそれらのタイトルも対象とします。
- **AI更新日報：** 未審査の項目は公式原文を表示します。完全な履歴が保持されます。
- **更新後の変更内容：** 更新後の初回起動時に、そのバージョンの変更内容を UI の言語で一度だけ表示します。新規インストールでは表示しません。

</details>

## Claude Code サイドペイン

Claude Code を離れずに、使用量、他の会話、バックグラウンド作業を確認できます。macOS・Windows 対応。

<p align="center"><img src="side-pane.en.png" alt="使用量、会話、バックグラウンド作業を表示する Claude Code サイドペイン" width="637"></p>

**表示されるもの**

- **使用量：** 5時間と週間の上限。
- **Claude の会話：** 権限の確認や MCP への入力を待つ会話は黄色で表示されます。
- **会話の通知：** 他の Claude の会話が完了したときや、あなたの入力を待ち始めたときに、プロジェクト名で始まる通知を表示します。
- **最新の回答：** 各会話の2行目に最新の回答を表示します。
- **キャッシュの残り時間：** 待機中や入力待ちの会話に、プロンプトキャッシュがあと何分有効かを表示します（例：「キャッシュ 3:42」）。残り1分で黄色になり、切れると「キャッシュ切れ」と表示します。
- **バックグラウンド作業：** Claude が Agent ツールで起動したサブエージェントと、その状態も表示します。

**有効にする手順**

1. usage のメニューバーメニュー（macOS）またはシステムトレイメニュー（Windows）で、**Claude Code** サブメニューの **サイドペイン** にチェックを入れます。
2. 新しい会話を開くか `/reload-plugins` を実行します。
3. ターミナル幅が144列以上なら右側に自動で開きます。狭い場合は `/usage-dash` を入力します。

<details>
<summary>互換性と更新</summary>

- mod 対応の新しい Claude Code が必要です。2.1.289 で確認済みです。
- パネルが右側に表示されるのは Claude Code のフルスクリーン表示のときだけで、それ以外は入力欄の上に表示されます。Windows 版ではパネルを有効にするとフルスクリーン表示も有効になり、パネルをオフにすると元に戻ります。
- macOS 標準の Terminal は256色のみ対応し、灰色の背景が出る場合があります。`/config` で ANSI ダークテーマを選んでください。
- usage アプリの起動時に、有効なパネルをアプリ内のバージョンへ自動更新します。

</details>

## テーマギャラリー

UIから直接 **25種類のビジュアルテーマ**を切り替えられます。

<p align="center">
  <img src="gallery.en.png" alt="クリスマスイブテーマ · 鳳凰テーマ · World Cup 2026テーマ · 手描きノートテーマ" />
</p>

<details>
<summary>他の21テーマを見る</summary>

<p align="center">
  <img src="classic.en.png" width="24%" align="top" alt="Classicテーマ" />
  <img src="matrix.en.png" width="24%" align="top" alt="Matrixテーマ" />
  <img src="win95.en.png" width="24%" align="top" alt="Windows 95テーマ" />
  <img src="newspaper.en.png" width="24%" align="top" alt="Newspaperテーマ" />
  <img src="cloud_observation.en.png" width="24%" align="top" alt="Cloud Observationテーマ" />
  <img src="aquarium.en.png" width="24%" align="top" alt="Aquariumテーマ" />
  <img src="prism_arcade.en.png" width="24%" align="top" alt="Prism Arcadeテーマ" />
  <img src="stained_glass.en.png" width="24%" align="top" alt="Stained Glassテーマ" />
  <img src="origami.en.png" width="24%" align="top" alt="Origamiテーマ" />
  <img src="black_hole.en.png" width="24%" align="top" alt="Black Holeテーマ" />
  <img src="lepidoptera.en.png" width="24%" align="top" alt="Lepidopteraテーマ" />
  <img src="migration.en.png" width="24%" align="top" alt="渡り鳥テーマ" />
  <img src="catppuccin.en.png" width="24%" align="top" alt="Catppuccinテーマ" />
  <img src="heart_monitor.en.png" width="24%" align="top" alt="心電図モニターテーマ" />
  <img src="maple.en.png" width="24%" align="top" alt="紅葉の夕暮れテーマ" />
  <img src="felt.en.png" width="24%" align="top" alt="ぬいぐるみのなかまテーマ" />
  <img src="skyline.en.png" width="24%" align="top" alt="スカイラインテーマ" />
  <img src="snow_village.en.png" width="24%" align="top" alt="雪国の小さな町テーマ" />
  <img src="firefly_forest.en.png" width="24%" align="top" alt="ホタルの森テーマ" />
  <img src="sun_moon_lake.en.png" width="24%" align="top" alt="日月潭テーマ" />
  <img src="sky_lanterns.en.png" width="24%" align="top" alt="平渓の天灯テーマ" />
</p>

</details>

## 比較

2026年10月時点。ccusage と TokenTracker はより多くの AI ツールに対応しています。`usage` は5つのツールとそのクォータに絞っています。

| 機能 | usage | ccusage | TokenTracker |
|---------|:-----:|:-------:|:------------:|
| メニューバー／システムトレイアプリ | macOS、Windows | — | macOS、Windows、Linux |
| トークンと費用のレポート | ✅ | ✅ | ✅ |
| 5時間・週ごとのクォータをリアルタイム表示 | ✅ | Claude の5時間ブロックの推定のみ | ✅ |
| Muse Codeのクォータ | ✅ | — | — |
| 公式ステータスページのサービス状況 | Claude、Codex | — | 8社 |
| Claude Code 支援機能（わかりやすいモード、進捗コンシェルジュ、初心者モードとクォータ認識モード、サイドペイン、ヘルスチェック） | ✅ | — | — |
| AI更新日報 | ✅ | — | — |
| オープンソースライセンス | AGPL-3.0 | MIT | MIT |

## 対象外となるケース

- ターミナルでのみ作業しており、バックグラウンドでメニューバーアイコンを実行したくない場合——単発で確認できる CLI ツールのほうが適しています。
- Claude Code、Codex、Antigravity、Grok CLI、Muse Code、Claude デスクトップのいずれも使用していない場合——`usage` が読み取るための使用量データが存在しません。
- Linux でメニューバーを使いたい場合。現在メニューバーがあるのは macOS と Windows のみですが、ターミナルインターフェース（`uvx usage-cli`）なら Linux でも動作します。

## Windows対応

Windowsでも主要機能をすべてネイティブで利用できます：macOSと同じ25種類のテーマを備えたシステムトレイUI、Claude Codeのステータスラインhook、Codex履歴の解析に対応しています。システムトレイUIにはMicrosoft Edge WebView2 Runtimeが必要ですが、通常はWindows 10/11に含まれています。

<details>
<summary>トレイアイコン、タスクバーラベル、その他の相違点</summary>

システムトレイのアイコンにはClaudeまたはCodexのセッションクォータの残量がパーセントで表示されます。右クリックメニューまたはパネルメニューの **トレイの表示元 → Claude Code / Codex** で切り替えると、即座に反映され、再起動後も保持されます（初期値：Claude）。Codexにセッション枠がない場合は週間クォータを使用し、ツールチップにもその枠を表示します。データがない場合は `--` を表示します。ツールチップにはカードが表示されているツールが並び、選択した表示元は常に先頭に表示されます。Windows のツールチップは 127 文字までのため、長い場合は末尾が切り捨てられます。左クリックでWebView2上にクォータテーマを開きます。右クリックメニューには「パネル切替…」「パネルの位置をリセット」「終了」もあります。更新、ログイン時に起動、更新確認はパネル側のメニューにあります。

メニューで **タスクバーにクォータを表示** を有効にすると、通知領域の左側に透明な `Codex: 残り 92%` ラベルを表示します。タスクバーの位置、画面倍率、明暗テーマに追従し、全画面表示やタスクバーの自動非表示時には隠れます。クリックするとパネルが開きます。ボタンの空き領域が足りない場合はタスクバーの外側に移動します。通常のアプリアイコンはメニュー用に残り、ラベルは選択した表示元とクォータ期間に連動します。 ラベルを右クリックすると、トレイアイコンと同じメニューが開きます。**タスクバーに表示するサービス** で最大4つのサービスを同時に表示でき、**トレイの数値** で残りと使用済みを切り替えられます。クォータを使い切ると、ラベルは回復までのカウントダウン表示に切り替わります。

パネルはトレイアイコンの隣ではなく作業領域の右下に開き、更新通知はシステムのYes/Noダイアログです。

</details>

## トラブルシューティング

メニューバーに `--` と表示される場合、通常は故障ではなく、まだローカルデータがないだけです。

| 症状 | 考えられる原因 | 対処法 |
|---------|--------------|-----|
| メニューバーに `--` と表示される | データがまだない、またはClaude Code hookが更新されていない | Codexで会話を一度実行します。Claude Codeでは「ステータスラインを設定」をクリックします（ソースから実行する場合は `python3 main.py --setup`） |
| `usage.app` 内の `main.py` を実行すると `ImportError` | バンドル版の `main.py` はアプリ内蔵のインタプリタが必要で、手動では実行できません | そのファイルは実行しないでください。アプリの「ステータスラインを設定」をクリックするか、リポジトリを clone してソースから実行します |
| 誤って「終了」を選んだ | プロセスが終了した | SpotlightまたはApplicationsから `usage.app` を再起動してください（`launchctl start com.lollapalooza.usage` はログイン時に起動を有効にしている場合のみ機能します）。 |
| 状態が「N minutes stale」と表示される | Claude Codeが実行されていない | Claude Codeを開いて実行したままにします |
| Codexセクションが空 | Codex履歴が見つからない | Codexで会話を実行してログを生成します |
| 今日のコストが$0.00と表示される | モデル価格情報がない | `~/.usage/pricing_cache.json` を削除するか、`USAGE_DEBUG=1` を確認します |
| Antigravityカードが表示されない | デスクトップアプリが起動しておらず、CLIも利用できない | Antigravityのデスクトップアプリを起動したままにするか、CLIをインストールしてサインインしてください |

## プライバシーとデータソース

- **ローカルログ：** Claude Code、Codex、Grok CLI、Muse Codeのトークンと費用はマシン上のログファイルから読み取られます。その内容がアップロードされることはありません。
- **Claude デスクトップ：** Claude Code CLI やステータスラインがなくても、Claude デスクトップを開いたままにしておけば、`usage` がローカルのプラン利用履歴を読み取ります。Cookie、ログイントークン、API呼び出しは不要です。リセット時刻はローカルキャッシュで確認できた場合のみ表示され、推測されることはありません。
- **Antigravity** は実際に使用している場合のみネットワーク接続が必要です。クォータはまず `agy -p /usage` で確認します。このコマンドはモデルを呼び出しません。CLI が使えないか取得に失敗した場合、usage は実行中の Antigravity デスクトップアプリに問い合わせます。接続先はこのコンピューターの `127.0.0.1` のみです。それでも取得できなければ、CLI がサインイン時に保存した OAuth 資格情報を使って Google の公式クォータエンドポイントに接続します。資格情報の保存先は CLI のバージョンによって異なり、macOS のキーチェーン、Windows の資格情報マネージャー、またはローカルの token ファイルです。`usage` はその資格情報を書き戻すことはなく、更新されたaccess tokenもメモリ内にのみ保持します。この呼び出し自体はクォータメタデータを読み取ります。
- **Muse クォータ：** Muse はローカルにクォータファイルを保存しません。`usage` はまずモデル呼び出しなしの `muse usage --json`（Muse 1.4.13 以降対応）を実行して返されたクォータを `~/.usage/muse_quota.json` に保存します。取得できない場合のみ、空のフォルダーで `--no-session-log` を付けて Muse 自身のサインインで `muse exec` を実行し、Muse に接続して小さなモデル呼び出しを行うため少量の Muse クォータを使います。Muse がインストールされ、会話があれば最初のスナップショットを取得します。スナップショットが5分を超えると、最大5分に1回 `muse usage --json` を再実行します。`muse exec` へのフォールバックは、スナップショットが30分を超え、新しい Muse の会話がある場合のみです。`muse exec` の失敗後は最低30分待ち、新たな Muse 使用があるまで再試行しません。`muse usage --json` がアカウントにサブスクリプションの割り当てがないと返した場合、`usage` はスナップショットを削除し、カードは表示されなくなります。カードは「セクションを非表示」で隠せます。
- **Codex の利用上限リセット：** Codex CLI がインストールされている場合、`usage` は最大 30 分ごとに `codex app-server` を起動し、利用上限リセットを問い合わせます（`account/rateLimits/read`）。値は Codex CLI があなたの Codex アカウントから取得します。モデル呼び出しはなく、クォータも消費しません。結果は `~/.usage/codex_reset_credits.json` に保存されます。
- **その他のバックグラウンドネットワーク通信：** 障害を知らせるためのClaudeとCodexの公開ステータスページ、コスト見積もり用の公開モデル価格表の取得（オフライン時は内蔵価格を使用）、およびときどき行われるGitHubでの新バージョン確認です。
- **初心者モード** はオンにしたときだけ通信します。あなた自身の Claude Code のログインを使い、Claude Code の最新の回答を Claude Haiku に送って用語を選びます。今回のポイントを選ぶため、変更箇所のコード（最大4,000文字）と、Claude が今回実行した読み取り専用ではないコマンド（最大1,500文字）も Haiku に送ります。Claude がファイルを変更したり、こうしたコマンドを実行したりしたときは、今回の依頼（最大6,000文字）も送ります。用語とポイントの履歴、Haiku の使用量は `~/.usage/glossary.json` に保存されます。
- **長期履歴：** Claude Code は既定で 30 日より古い会話記録を削除します。アプリの起動中、`usage` は 6 時間ごとに日別の合計を `~/.usage/usage_snapshot.json` と `~/.usage/year_ledger.json` に保存するため、レポートで古い日も確認できます。これらはローカルにのみ保存されます。新しいコンピューターに移行するときは、`~/.usage/` フォルダーごとコピーしてください。

<details>
<summary>Claude デスクトップの利用枠読み取り方法</summary>

Claude Code の利用枠ファイルがない場合、`usage` はローカルの `plan-usage-history.json` を読み取ります（Windows の Microsoft Store 版も対応）。ローカルの Chromium HTTP キャッシュに新しい応答があり、組織が一致する場合は、セッションと週間の正確なリセット時刻も読み取ります。Chromium の2種類のキャッシュ形式（ブロック形式と、現行の macOS 版デスクトップが使うシンプル形式）の両方に対応しています。履歴ファイルがない場合はこのキャッシュだけから利用枠を読み取りますが、Claude Code がサインインしている組織の、2時間以内の応答に限ります。新しいキャッシュを履歴のサンプリングより優先し、古いキャッシュは割合が一致する場合だけ使用します。キャッシュがない、形式が未対応、古い、またはデータが一致しない場合はカウントダウンを不明とします。

デスクトップのサンプルは通常5〜15分ごとに更新されます。パネルにデータの経過時間を表示し、30分を超えると古いデータとマークされ、2時間を超えると非表示にします。Claude Code にサインインしている場合はその組織の記録だけを使い、そうでない場合は最新の記録を使います。カスタムプロファイルは検索しません。これらの利用枠キャッシュにプロジェクト別のトークン数はありません。デスクトップのセッションが `~/.claude/projects/` 配下に互換性のある Claude Code ログも書き込む場合、既存のプロジェクト・トークンレポートで集計されます。

</details>

### コード署名ポリシー

Free code signing provided by [SignPath.io](https://about.signpath.io/), certificate by [SignPath Foundation](https://signpath.org/).

チームの役割：

- コミッターおよびレビュアー：[aqua5230](https://github.com/aqua5230)
- 承認者：[aqua5230](https://github.com/aqua5230)

プライバシーポリシー：本プログラムは、ユーザーまたはプログラムをインストールもしくは操作する人が明確に要求しない限り、他のネットワークシステムにいかなる情報も転送しません。`usage` があなたの代わりに行うネットワーク呼び出しと、それを避ける方法については、[プライバシーとデータソース](#プライバシーとデータソース)をご覧ください。

## 開発

ソースからのビルド、カスタムエージェントの設定、またはターミナルTUIの実行については、**[開発ドキュメント](DEVELOPMENT.md)**をご覧ください。

## ライセンス

AGPL-3.0-onlyの下でライセンスされています（[LICENSE](../LICENSE)を参照）。フォークまたは変更版を再配布する場合は、原作者を明記し、次へのリンクを付けてください。
https://github.com/aqua5230/usage
