# sandbox-agent-handson

このリポジトリは、OpenAI Agents SDK の SandboxAgent を Unix Local sandbox で実行し、`buggy-calculator/` に入っている小さな計算機プログラムの失敗テストを自動で直すためのハンズオン用プログラムです。

SandboxAgent は、ローカルの `buggy-calculator/` を sandbox 内では `repo/` として受け取り、`repo/AGENTS.md` の指示に従ってテストを実行します。テストが失敗した場合は `skills/debug-failing-tests/` のスキルを使い、最小限の修正を加えてから再度テストを実行する、という流れを想定しています。

## 全体構成

```text
.
├── run_agent.py
├── sandbox_agent/
│   ├── build_agent.py
│   ├── run_sandbox_agent.py
│   ├── stream_event_printer.py
│   └── workspace_export.py
├── buggy-calculator/
│   ├── AGENTS.md
│   ├── calculator.py
│   └── tests/test_calculator.py
├── skills/
│   ├── INDEX.md
│   └── debug-failing-tests/SKILL.md
├── memories/
│   ├── MEMORY.md
│   └── memory_summary.md
└── pyproject.toml
```

主な役割は次の通りです。

- `run_agent.py`: コマンドラインから実行する入口です。
- `sandbox_agent/run_sandbox_agent.py`: 引数を解釈し、Unix Local sandbox を作成し、SandboxAgent をストリーミング実行します。
- `sandbox_agent/build_agent.py`: SandboxAgent、manifest、memory、run config を組み立てます。
- `sandbox_agent/stream_event_printer.py`: モデル本文、tool call、tool output などのストリーミングイベントを標準出力に表示します。
- `sandbox_agent/workspace_export.py`: 実行後の sandbox workspace を `artifacts/latest-workspace/` に展開します。
- `buggy-calculator/`: Agent が修正対象として扱う教材用プログラムです。
- `skills/`: Agent に渡すスキル定義です。現在は失敗テスト修正用の `debug-failing-tests` だけがあります。
- `memories/`: Agent の Memory capability が読み書きする長期記憶用ディレクトリです。

標準出力に表示されるAgentイベントの詳細は [agent-operation.md](agent-operation.md) を参照してください。
`artifacts/` 配下に残る実行結果の詳細は [agent-artifacts.md](agent-artifacts.md) を参照してください。

## 実行時の流れ

1. `run_agent.py` が `sandbox_agent.run_sandbox_agent.main()` を呼び出します。
2. `OPENAI_API_KEY` が未設定の場合は、API を使う実行をスキップして終了します。
3. API キーがある場合、`UnixLocalSandboxClient` が一時ディレクトリ上に sandbox workspace を作ります。
4. manifest により、ローカルの `buggy-calculator/` が sandbox 内の `repo/` に、`memories/` が `memories/` に配置されます。
5. Agent には `Filesystem`、`Shell`、`Skills`、`Memory` の capability が付与されます。
6. Agent は `repo/` のテストを実行し、失敗を修正し、再度テストを実行するよう指示されます。
7. 実行中のモデル出力や tool call は `StreamEventPrinter` により標準出力へ表示されます。
8. 成否にかかわらず sandbox を閉じ、最終 workspace を `artifacts/latest-workspace/` に export します。
9. Unix Local sandbox の一時 workspace を削除します。

## 前提条件

- Unix 系のローカル環境で実行すること。
- Python 3.14 系が使えること。このリポジトリでは `.python-version` に `3.14` が指定されています。
- `uv` が使えること。
- OpenAI API を利用できること。
- `OPENAI_API_KEY` が設定されていること。
- テスト実行用に `pytest` が使えること。
- SandboxAgent の custom tool / sandbox 実行に対応したモデルを利用すること。既定値は `gpt-5.4-mini` です。

依存関係は `pyproject.toml` に定義されています。

```bash
uv sync
```

API キーは次のように設定します。

```bash
export OPENAI_API_KEY="sk-..."
```

モデルは `OPENAI_SANDBOX_MODEL` または `--model` で変更できます。

```bash
export OPENAI_SANDBOX_MODEL="gpt-5.4-mini"
```

## 起動方法

基本の起動コマンドは次の通りです。

```bash
uv run python run_agent.py
```

主なオプションは次の通りです。

```bash
uv run python run_agent.py \
  --model gpt-5.4-mini \
  --export-dir artifacts/latest-workspace \
  --snapshot-dir artifacts/snapshots \
  --max-turns 20
```

- `--model`: SandboxAgent に使うモデルです。未指定時は `OPENAI_SANDBOX_MODEL`、それも未設定なら `gpt-5.4-mini` です。
- `--export-dir`: 実行後の workspace を展開するディレクトリです。
- `--snapshot-dir`: sandbox snapshot を保存するディレクトリです。
- `--max-turns`: Agent 実行の最大 turn 数です。

`OPENAI_API_KEY` が未設定の場合は、次のようなメッセージを出して終了します。

```text
Skipping API-backed SandboxAgent: OPENAI_API_KEY is not set.
Please set OPENAI_API_KEY and run it again.
```

## 期待される実行結果

正常に動作すると、標準出力には次のような情報が表示されます。

- Unix Local sandbox で実行していること。
- sandbox workspace root。
- Agent に渡した prompt。
- モデルの本文出力。
- `python -m pytest -q` などの shell tool call。
- tool call の出力。
- 最終メッセージ。
- export 先の `artifacts/latest-workspace/`。

最終的には、sandbox 内で修正された workspace が `artifacts/latest-workspace/` に保存されます。主に確認する場所は次の通りです。

```text
artifacts/latest-workspace/
├── repo/
│   ├── AGENTS.md
│   ├── calculator.py
│   └── tests/test_calculator.py
└── memories/
    ├── MEMORY.md
    └── memory_summary.md
```

期待される修正結果は、`repo/` 内でテストが成功する状態です。`buggy-calculator/` の元ファイルは教材用にバグを含んでいるため、Agent の作業結果は export 後の `artifacts/latest-workspace/repo/` 側で確認します。
