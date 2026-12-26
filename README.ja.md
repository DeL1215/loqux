<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/hero-dark.svg">
    <img src="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/hero-light.svg" alt="Loqux: the fast way to build voice agents that see, speak, and act." width="100%">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/DeL1215/loqux/blob/main/README.md">English</a> ·
  <a href="https://github.com/DeL1215/loqux/blob/main/README.zh-TW.md">繁體中文</a> ·
  <a href="https://github.com/DeL1215/loqux/blob/main/README.zh-CN.md">简体中文</a> ·
  <b>日本語</b>
</p>

<p align="center">
  <b>ロボットとシンプルな AI アシスタントのために。</b><br>
  Python の関数が書ければ、音声エージェントが作れます。
</p>

<p align="center">
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/python-3.11%2B-57606a?style=flat-square&labelColor=24292f" alt="Python 3.11+"></a>
  <a href="https://github.com/DeL1215/loqux/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-Apache%202.0-57606a?style=flat-square&labelColor=24292f" alt="License: Apache 2.0"></a>
  <a href="#プロジェクトの状況"><img src="https://img.shields.io/badge/status-beta-3563e0?style=flat-square&labelColor=24292f" alt="Status: beta"></a>
</p>

<p align="center">
  <a href="#クイックスタート"><b>クイックスタート</b></a> ·
  <a href="https://github.com/DeL1215/loqux/blob/main/docs/guide.md"><b>ガイド</b></a> ·
  <a href="https://github.com/DeL1215/loqux/blob/main/docs/reference.md"><b>リファレンス</b></a> ·
  <a href="https://github.com/DeL1215/loqux/tree/main/examples"><b>サンプル</b></a>
</p>

ロボットに声を与えたり、机の上に置く AI アシスタントを作ったりできます。Loqux は、マイク、スピーカー、カメラを、会話ができ、ものを見て、あなたの Python コードを実行する音声エージェントに変えます。すべての処理がストリーミングなので、答えの最初の一文ができた時点で話し始めます。モデルはクラウドで動くため、ノートパソコンや小型のシングルボードコンピューターで十分です。

## ひと目でわかる Loqux

```python
from typing import Literal
from loqux import Peripherals, VoiceAgent

agent = VoiceAgent(
    prompt="You are Pixel, a small robot on wheels.",
    mode="voice_control",            # Claude にコマンドの実行を許可
    peripherals=Peripherals(),       # 既定のマイク、スピーカー、カメラ
)

@agent.command
def move(direction: Literal["forward", "back"], meters: float):
    """Drive forward or back. At most 2 meters."""
    print(f"Moving {direction} {meters} m")    # モーターのコードに置き換える

agent.open(keep_open=True)           # 聞き続ける
agent.run()                          # Ctrl+C まで実行
```

*「go forward one meter」*（1 メートル前に進んで）と話しかけると、Pixel は *「Okay, moving forward one meter」* と声で答え、`move(direction="forward", meters=1.0)` を呼び出します。

## 特長

<table>
  <tr>
    <td width="50%" valign="top"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/camera-dark.svg"><img src="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/camera-light.svg" width="20" height="20" align="absmiddle" alt=""></picture> <b>見える</b><br>発言のたびにその瞬間の画像が送られるので、目の前のものについて答えられます。</td>
    <td width="50%" valign="top"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/terminal-dark.svg"><img src="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/terminal-light.svg" width="20" height="20" align="absmiddle" alt=""></picture> <b>行動できる</b><br>型を付けた Python 関数が、Claude の呼び出せるコマンドになります。バックグラウンドでの実行も、結果を待つこともできます。</td>
  </tr>
  <tr>
    <td valign="top"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/speech-dark.svg"><img src="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/speech-light.svg" width="20" height="20" align="absmiddle" alt=""></picture> <b>話し終わりがわかる</b><br>間の長さだけでなく、話の内容から音声認識サービスが判断します。</td>
    <td valign="top"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/microphone-dark.svg"><img src="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/microphone-light.svg" width="20" height="20" align="absmiddle" alt=""></picture> <b>聞くタイミングは自由</b><br>常に聞くことも、ボタンやウェイクワードなど、自分のコードから始めることもできます。</td>
  </tr>
  <tr>
    <td valign="top"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/plug-dark.svg"><img src="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/plug-light.svg" width="20" height="20" align="absmiddle" alt=""></picture> <b>オンラインツールを使える</b><br>リモートの <a href="https://modelcontextprotocol.io/">MCP</a> サーバーに接続して、検索や天気などのサービスを利用できます。</td>
    <td valign="top"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/globe-dark.svg"><img src="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/icons/globe-light.svg" width="20" height="20" align="absmiddle" alt=""></picture> <b>あなたの言語で話せる</b><br>音声サービスが対応しているすべての言語で使えます。</td>
  </tr>
</table>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/pipeline-dark.svg">
    <img src="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/pipeline-light.svg" alt="A camera and a microphone feed a vision language model; it speaks through text to speech and a speaker, runs actions, and can call online tools." width="100%">
  </picture>
</p>

頭脳は Claude、音声認識と音声合成は ElevenLabs が担当します。各ステップの詳細は[仕組み](https://github.com/DeL1215/loqux/blob/main/docs/how-it-works.md)（英語）をご覧ください。

## Loqux を選ぶ理由

Loqux の目的は一つ、人が目の前で話しかけるロボットやシンプルなアシスタントを作ることです。汎用の音声 AI フレームワークなら、電話サポートからビデオ通話まで、ほとんどの音声アプリを作れます。Loqux はあえて機能を絞り、すぐに動くところまでたどり着けるようにしました。パイプラインを自分で組み立てる代わりに、数行のコードで済みます。

- **音声 AI の知識は不要。** 書くのは `VoiceAgent`、プロンプト、そして `@agent.command` を付けた関数だけです。ストリーミング、話し終わりの判定、再接続、再生は Loqux が処理します。
- **デバイス上でそのまま動作。** 動かしているコンピューターのマイク、スピーカー、カメラを使います。メディアサーバー、WebRTC ルーム、ブラウザークライアントは不要です。
- **GPU は不要。** モデルはすべてクラウドで動くので、シングルボードコンピューターで十分です。
- **現実の環境を想定した設計。** コマンドはセンサーの値や画像を返せます。デバイスの状態は毎ターン送られ、エージェントはいつでも止められます。ネットワークが切れると通知されるので、ハードウェアを安全に停止できます。

電話やブラウザーのクライアント、多数のモデルプロバイダー、ローカルモデルが必要な場合は、汎用フレームワークを選んでください。Loqux が対応しているのは Claude と ElevenLabs だけです。

## インストール

```bash
pip install loqux
```

Python 3.11 以降、[Anthropic の API キー](https://console.anthropic.com/)、[ElevenLabs の API キー](https://elevenlabs.io/app/settings/api-keys)が必要です。どちらのサービスも従量課金です。Linux では `sudo apt install libportaudio2` も実行してください。

Loqux は Windows と Linux（ARM のシングルボードコンピューターを含む）で動作します。macOS ではまだテストしていません。

## クイックスタート

```bash
loqux setup      # API キーを入力して声を選ぶ（.env に保存して確認）
loqux chat       # 文字で会話（Anthropic のキーだけで使える）
loqux run        # 声で会話
```

<p align="center">
  <img src="https://raw.githubusercontent.com/DeL1215/loqux/main/docs/images/terminal.png" alt="The terminal after loqux run: the Loqux portrait in colored text, then an example conversation. You: What am I holding? Assistant: A blue coffee mug, and it looks empty. Time for a refill?" width="720">
</p>

`loqux run` を実行したら、そのまま話しかけてください。声で返事をし、双方の会話を画面に表示します。話している途中で Enter を押すと回答を止め、それ以外のときに押すと聞き取りを一時停止・再開します。終了は Ctrl+C です。`loqux devices` でデバイスを一覧表示し、`loqux run --microphone USB --camera 1` で選べます。カメラを使わない場合は `--camera none` を付けます。

> [!NOTE]
> Loqux は話している間は聞き取りをしないため、自分の声をあなたの声と取り違えることはありません。声で割り込むことはできないので、Enter を押すか、プログラムから `agent.interrupt()` を呼び出してください。

## 使い方

### 聞き取り

```python
from loqux import Peripherals, VoiceAgent

agent = VoiceAgent(prompt="You are a friendly assistant. Keep your answers short.",
                   peripherals=Peripherals())
agent.open(keep_open=True)
agent.run()
```

Loqux は `open()` を呼び出してから聞き取りを始めます。`keep_open=True` を付けると、`close()` を呼び出すまで聞き続けます。付けない場合は、一つの発言や質問を聞き終えると止まるので、押して話すボタンに向いています。ボタン、ウェイクワード、割り込みについては[聞き取りと停止](https://github.com/DeL1215/loqux/blob/main/docs/guide.md#listening-and-stopping)（英語）をご覧ください。

`Peripherals` は、聞く・話す・見るために使うデバイスです。`Peripherals(microphone="USB", camera=1)` のように、名前か番号で選びます。使えるデバイスは `Peripherals.list()` で確認できます。

既定では、高速な Claude Haiku 5.5 が答えます。別のモデルを使うには `llm=AnthropicLLM(model="claude-sonnet-5-5")` を渡します。

### アクション

Claude は、型ヒントと docstring から各コマンドの働きを理解します。単位や制限はそこに書いてください。コマンドが使えるのは `mode="voice_control"` のときだけです。既定の `mode="voice_only"` は会話専用なので、コマンドを消さずに制御をオフにできます。コマンドは、センサーの値や画像など、Claude が使う情報を返すこともできます。詳しくは[コマンド](https://github.com/DeL1215/loqux/blob/main/docs/guide.md#commands)（英語）をご覧ください。

### 視覚

カメラがあれば、視覚は常にオンです。話し終えた瞬間に撮った画像が発言と一緒に送られるので、*「私が持っているのは何？」* と尋ねたり、ロボットに *「コップを取って」* と頼んで、まずコップの場所を見てもらったりできます。会話に残る画像は最新の 2 枚だけなので、長く話しても遅くなったり費用がかさんだりしません。カメラがない場合は、一度だけ知らせて、視覚なしで動き続けます。`Peripherals(camera=None)` を渡すと、カメラを開かず、画像も送りません。

カメラが使われていることを周りの人に知らせるには、撮影のたびに反応させます。

```python
@agent.on_picture
def camera_in_use(picture):
    led.blink()
```

> [!IMPORTANT]
> 画像は、あなたの発言と一緒に Anthropic へ送られます。カメラが使われていることを、デバイスの周りの人に知らせてください。

### ほかの言語

使う言語をプロンプトで Claude に伝え、音声サービスの言語も設定します。

```python
from loqux import ElevenLabsASR, ElevenLabsTTS, Peripherals, VoiceAgent

agent = VoiceAgent(
    prompt="You are a friendly assistant. Reply in Japanese.",
    asr=ElevenLabsASR(language="ja"),
    tts=ElevenLabsTTS(language="ja"),
    peripherals=Peripherals(),
)
```

`ElevenLabsASR` は音声認識、`ElevenLabsTTS` は音声合成のサービスです。中国語の場合、ElevenLabs の認識結果は簡体字ですが、`language="zh"` を指定すると、Loqux が [OpenCC](https://github.com/BYVoid/OpenCC) で台湾の繁体字に変換します。簡体字のままにするには `ElevenLabsASR(language="zh", opencc=None)` を渡します。

## プライバシー

Loqux 自身のサーバーはありませんが、利用するサービスにデータを送ります。

| データ | 送信先 | タイミング |
|---|---|---|
| マイクの音声 | ElevenLabs（音声認識） | 聞き取り中に、誰かが話し始めてからのみ。発話の検出はデバイス上で行います |
| 発言の内容と、それまでの会話 | Anthropic（Claude の回答） | 毎ターン |
| カメラの画像 | Anthropic | 視覚がオンの間、毎ターン |
| 回答のテキスト | ElevenLabs（音声合成） | 回答のたび |
| Claude からオンラインツールへの問い合わせ | 接続した MCP サーバー | Claude がツールを使うとき |

ウェイクワードの検出など、自分で処理する音声や画像は、あなたのコードが送信しない限りデバイスに残ります。デバイスが聞き取りと撮影をすることを、周りの人に知らせてください。データの取り扱いについては、[Anthropic](https://www.anthropic.com/legal/privacy) と [ElevenLabs](https://elevenlabs.io/privacy-policy) のプライバシーポリシーをご覧ください。画像を送らないようにするには、`Peripherals(camera=None)` を使うか、`loqux run --camera none` を実行します。

## トラブルシューティング

<details>
<summary><b>声が届かない、または別のスピーカーから音が出る</b></summary>

`loqux devices` でデバイスを一覧表示し、番号か名前の一部で選びます。コマンドでは `loqux run --microphone USB`、Python では `Peripherals(microphone="USB")` です。

</details>

<details>
<summary><b>Linux で PortAudio のエラーが出る</b></summary>

`sudo apt install libportaudio2` を実行してください。音声サービスに接続できないと表示された場合は、`pulseaudio --start` で起動します。PipeWire を使うシステムでは `systemctl --user start pipewire pipewire-pulse` を実行します。

</details>

<details>
<summary><b><code>No camera</code> という警告が出る</b></summary>

カメラが見つからないため、視覚なしで動いています。カメラを接続するか、`--camera` または `Peripherals(camera=...)` で選んでください。警告を消すには `--camera none` または `Peripherals(camera=None)` を使います。

</details>

<details>
<summary><b>中国語が簡体字で認識される</b></summary>

言語を設定してください：`ElevenLabsASR(language="zh")`。

</details>

<details>
<summary><b>API キーが使えない</b></summary>

`loqux setup --check` を実行すると、どのキーに問題があるのか、その理由も確認できます。

</details>

そのほかの問題は [issue](https://github.com/DeL1215/loqux/issues) でお知らせください。

## ドキュメント

以下のドキュメントは英語です。

- [ガイド](https://github.com/DeL1215/loqux/blob/main/docs/guide.md)：聞き取りと停止、コマンド、視覚、デバイス、テキスト入力、オンラインツール（MCP）、設定ファイル、エラー
- [リファレンス](https://github.com/DeL1215/loqux/blob/main/docs/reference.md)：すべてのオプション、デコレーター、メソッド
- [仕組み](https://github.com/DeL1215/loqux/blob/main/docs/how-it-works.md)：話し終わりの判定、遅延、接続、独自プロバイダーの作り方
- [サンプル](https://github.com/DeL1215/loqux/tree/main/examples)

## プロジェクトの状況

Loqux は現在ベータ版です。バージョン 1.0 までは API が変わる可能性があります。

## ライセンス

Loqux は [Apache License 2.0](https://github.com/DeL1215/loqux/blob/main/LICENSE) で提供しています。

Copyright 2026 Ting-I Lu

ロゴの人物像は、生成 AI の助けを借りて制作しました。

この文書は[英語版](https://github.com/DeL1215/loqux/blob/main/README.md)の翻訳です。相違がある場合は英語版が優先します。
