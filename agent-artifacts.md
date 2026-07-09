# Agent Artifacts

このドキュメントは、`uv run python run_agent.py` の実行後に作成される `artifacts/` 配下のディレクトリとファイルを説明します。

`artifacts/` は、このアプリがSandboxAgentの実行結果をローカルで確認できるように残す成果物ディレクトリです。主に次の2種類があります。

- `artifacts/latest-workspace/`: 最後に実行したsandbox workspaceの展開結果
- `artifacts/snapshots/`: Unix Local sandbox のsnapshot tar

## 全体構造

現在の実行結果は、おおむね次の構造になります。

```text
artifacts/
├── latest-workspace/
│   ├── .agents/
│   │   ├── INDEX.md
│   │   └── debug-failing-tests/SKILL.md
│   ├── memories/
│   │   ├── MEMORY.md
│   │   ├── memory_summary.md
│   │   ├── phase_two_selection.json
│   │   ├── raw_memories.md
│   │   ├── raw_memories/
│   │   │   └── run-*.md
│   │   ├── rollout_summaries/
│   │   │   └── run-*.md
│   │   └── skills/
│   ├── repo/
│   │   ├── AGENTS.md
│   │   ├── calculator.py
│   │   ├── tests/test_calculator.py
│   │   ├── .pytest_cache/
│   │   └── __pycache__/
│   └── sessions/
│       └── run-*.jsonl
└── snapshots/
    └── *.tar
```

## 作成タイミング

`run_sandbox_agent_streamed()` は、実行時に `UnixLocalSandboxClient.create()` で一時workspaceを作成します。その後、`Runner.run_streamed()` でAgentを実行します。

実行が成功しても失敗しても、`finally` で `close_export_delete()` が呼ばれます。

```mermaid
sequenceDiagram
    autonumber
    participant App as run_sandbox_agent.py
    participant Sandbox as UnixLocal sandbox
    participant Export as export_workspace()
    participant Artifacts as artifacts/
    participant Client as UnixLocalSandboxClient

    App->>Sandbox: create(manifest, snapshot)
    Sandbox-->>App: 一時workspace
    App->>Sandbox: Runner.run_streamed(...)
    Sandbox-->>App: Agent実行結果
    App->>Sandbox: sandbox.aclose()
    App->>Export: export_workspace(sandbox, artifacts/latest-workspace)
    Export->>Sandbox: persist_workspace()
    Sandbox-->>Export: workspace tar stream
    Export->>Artifacts: .latest-workspace.tmp に展開
    Export->>Artifacts: 成功後 latest-workspace に置き換え
    App->>Client: delete(sandbox)
```

`latest-workspace/` は毎回置き換えられます。古い `latest-workspace/` は残りません。一方、`snapshots/` には実行ごとのtarが複数残ることがあります。

## latest-workspace/

`latest-workspace/` は、sandbox内の最終workspaceをローカルに展開したものです。

このプログラムでは、`build_manifest()` がローカルの `buggy-calculator/` と `memories/` をsandboxに投入します。さらに、実行中にSDKやtoolが `.agents/`、`sessions/`、Memory生成物、pytest cacheなどを追加します。

`latest-workspace/` は、Agentが実際に見て、編集して、テストを実行した後の状態を見る場所です。元の `buggy-calculator/` ではなく、Agentによる修正結果は `artifacts/latest-workspace/repo/` 側を確認します。

## latest-workspace/repo/

`repo/` は、sandbox内での修正対象リポジトリです。ローカルの `buggy-calculator/` が `repo/` という名前で配置されています。

主なファイルは次の通りです。

| パス | 内容 |
| --- | --- |
| `repo/AGENTS.md` | Agentに対する対象repo固有の指示です。テストコマンドや修正ルールが書かれています。 |
| `repo/calculator.py` | Agentが修正する計算機プログラムです。実行後は修正済みの内容になります。 |
| `repo/tests/test_calculator.py` | Agentが実行するテストです。 |
| `repo/.pytest_cache/` | pytest実行時に作られるcacheです。 |
| `repo/__pycache__/` | Python実行時に作られるbytecode cacheです。 |

`repo/.pytest_cache/` と `repo/__pycache__/` は実行時副産物です。動作確認には役立つことがありますが、通常はソースとして読む必要はありません。

## latest-workspace/.agents/

`.agents/` は、SandboxAgentが利用できるSkillをworkspace内に展開したものです。

このアプリでは、`build_sandbox_agent()` で次のcapabilityを付与しています。

```python
Skills(from_=_directory(ROOT / "skills"))
```

その結果、ローカルの `skills/` がsandbox内では `.agents/` に展開されます。

| パス | 内容 |
| --- | --- |
| `.agents/INDEX.md` | 利用可能なSkill一覧です。 |
| `.agents/debug-failing-tests/SKILL.md` | 失敗テスト修正用Skillの手順です。 |

Agentが「debug-failing-tests skillを使用してください」という指示を受けたとき、この `.agents/` 配下の定義を参照します。

## latest-workspace/sessions/

`sessions/` は、Agentの1回の実行内容をJSONLで保存するディレクトリです。

例:

```text
latest-workspace/sessions/run-22b8f0d84da1423189174b13b00cdc79.jsonl
```

JSONLは「1行 = 1つのJSONオブジェクト」という形式です。1行の中に、モデルの発話、tool call、tool output、最終出力などがまとまっています。

主なフィールドは次の通りです。

| フィールド | 内容 |
| --- | --- |
| `updated_at` | セッション記録の更新時刻です。 |
| `rollout_id` | この実行を識別するIDです。Memoryファイル名にも使われます。 |
| `input` | 実行時の入力です。 |
| `generated_items` | モデル発話、tool call、tool outputなどの一覧です。 |
| `terminal_metadata` | 実行の終了状態や例外有無です。 |
| `final_output` | Agentの最終回答です。 |

読みやすくする場合は、元の `.jsonl` を直接整形せず、pretty表示用の別ファイルを作るのが安全です。

```bash
uv run python - <<'PY'
import json
from pathlib import Path

src = Path("artifacts/latest-workspace/sessions/run-22b8f0d84da1423189174b13b00cdc79.jsonl")
dst = src.with_suffix(".pretty.json")

records = [
    json.loads(line)
    for line in src.read_text(encoding="utf-8").splitlines()
    if line.strip()
]

dst.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
print(dst)
PY
```

## latest-workspace/memories/

`memories/` は、SandboxAgentのMemory capabilityが使う長期記憶用ディレクトリです。

ローカルの `memories/` が初期状態としてsandboxに投入され、実行後にMemory生成フェーズが次回以降に使える情報を追記・整理します。

主なファイルは次の通りです。

| パス | 内容 |
| --- | --- |
| `memories/MEMORY.md` | 長期記憶の本体です。検索しやすい形で、再利用可能な知識がまとまります。 |
| `memories/memory_summary.md` | 次回以降のAgentが最初に読みやすい要約・索引です。 |
| `memories/raw_memories.md` | Memory生成フェーズの入力として使われるraw memoryの統合ファイルです。 |
| `memories/raw_memories/run-*.md` | 1回の実行から抽出されたraw memoryです。 |
| `memories/rollout_summaries/run-*.md` | 1回の実行内容を要約した記録です。 |
| `memories/phase_two_selection.json` | Memory consolidationでどのrunを選んだかの記録です。 |
| `memories/skills/` | Memory側が生成・更新する追加Skill用ディレクトリです。空の場合もあります。 |

`MEMORY.md` と `memory_summary.md` は、次回以降のAgent実行に影響します。手で編集する場合は、実行ログではなく安定して再利用できる情報だけを残すのが前提です。

## latest-workspace/memories とローカル memories の違い

ローカルの `memories/` は、次回のsandboxに投入される初期Memoryです。

`artifacts/latest-workspace/memories/` は、今回のsandbox実行後のMemoryです。今回の実行でMemory生成が行われた場合、こちらの方が新しい内容になります。

必要に応じて、`artifacts/latest-workspace/memories/` の内容をローカルの `memories/` に反映すると、次回実行にもMemoryが引き継がれます。ただし、不要な実行ログや一時的な情報まで取り込まないように注意してください。

## snapshots/

`artifacts/snapshots/` は、`LocalSnapshotSpec(base_path=snapshot_dir)` によって使われるsnapshot保存先です。

例:

```text
artifacts/snapshots/8513de70-27b2-495d-ae82-4565d465d88e.tar
```

snapshot tarには、sandbox workspaceの内容が含まれます。中身は次のように確認できます。

```bash
tar -tf artifacts/snapshots/8513de70-27b2-495d-ae82-4565d465d88e.tar | head
```

snapshotは主にSDKがsandbox状態を保存・復元するために使うものです。普段の確認には `latest-workspace/` を見れば十分です。

## 消してよいもの

`artifacts/` は実行結果なので、基本的には再生成できます。

消してよい代表例:

- `artifacts/latest-workspace/repo/.pytest_cache/`
- `artifacts/latest-workspace/repo/__pycache__/`
- `artifacts/latest-workspace/repo/tests/__pycache__/`
- 古い `artifacts/snapshots/*.tar`
- 不要になった `artifacts/latest-workspace/`

ただし、次のものは内容確認や次回Memory反映に使う可能性があります。

- `artifacts/latest-workspace/repo/calculator.py`
- `artifacts/latest-workspace/sessions/run-*.jsonl`
- `artifacts/latest-workspace/memories/MEMORY.md`
- `artifacts/latest-workspace/memories/memory_summary.md`
- `artifacts/latest-workspace/memories/rollout_summaries/*.md`

## 注意点

- `latest-workspace/` は最後の実行結果で置き換わります。過去実行を残したい場合は、別名でコピーしてから次を実行してください。
- `sessions/*.jsonl` は通常のJSONファイルではなくJSONLです。直接整形して改行を入れると、JSONLとしての形式が変わります。
- `snapshots/*.tar` や `sessions/*.jsonl` には、実行時の出力やローカルパスが含まれることがあります。GitHubに公開する前に、コミット対象から外すのが無難です。
- `repo/` はsandbox内のコピーです。元の教材コードは `buggy-calculator/` にあります。
