# Agent Operation

このドキュメントは、`uv run python run_agent.py` の標準出力がどの処理・イベントに対応しているかを説明します。

この標準出力は主に [sandbox_agent/stream_event_printer.py](sandbox_agent/stream_event_printer.py) の `StreamEventPrinter` が、OpenAI Agents SDK の `streamed_run.stream_events()` から受け取ったイベントを表示したものです。一部の行は、sandbox作成やworkspace exportのように [sandbox_agent/run_sandbox_agent.py](sandbox_agent/run_sandbox_agent.py) 側で直接 `print()` しています。

## 全体像

```mermaid
sequenceDiagram
    autonumber
    actor User as ユーザー
    participant CLI as run_agent.py
    participant App as run_sandbox_agent.py
    participant Sandbox as UnixLocal sandbox
    participant Runner as Agents SDK Runner
    participant Agent as SandboxAgent / Model
    participant Tools as Sandbox tools
    participant Printer as StreamEventPrinter
    participant Export as workspace_export.py

    User->>CLI: uv run python run_agent.py
    CLI->>App: main()
    App->>App: 引数解析 / OPENAI_API_KEY確認
    App->>Sandbox: UnixLocalSandboxClient.create(manifest, snapshot)
    Sandbox-->>App: 一時workspaceを作成
    App->>App: 実行開始情報をprint
    App->>Runner: Runner.run_streamed(agent, prompt, run_config)

    loop streamed_run.stream_events()
        Runner-->>Printer: agent_updated_stream_event
        Printer-->>User: [agent] ...

        Agent-->>Runner: text delta
        Runner-->>Printer: raw_response_event(ResponseTextDeltaEvent)
        Printer-->>User: [model:text] ...

        Agent-->>Runner: tool call arguments delta
        Runner-->>Printer: raw_response_event(ResponseFunctionCallArgumentsDeltaEvent)
        Printer-->>User: [model:tool_args] ...

        Runner-->>Printer: run_item_stream_event(tool_call_item)
        Printer-->>User: [tool:call] ...

        Runner->>Tools: exec_command / apply_patch
        Tools->>Sandbox: shell実行 / ファイル編集
        Sandbox-->>Tools: stdout, stderr, exit code / patch結果
        Tools-->>Runner: tool output

        Runner-->>Printer: run_item_stream_event(tool_call_output_item)
        Printer-->>User: [tool:output] ...
    end

    Runner-->>Printer: run_item_stream_event(message_output_item)
    Printer-->>User: [message:complete] ...
    App->>Printer: finish()
    Printer-->>User: Stream complete.

    App->>Sandbox: sandbox.aclose()
    App->>Export: export_workspace(sandbox, artifacts/latest-workspace)
    Export-->>App: export先path
    App->>Sandbox: client.delete(sandbox)
    App-->>User: Final output
```

## 出力ラベルの意味

| 出力 | 発生元イベント | 意味 |
| --- | --- | --- |
| `Starting SandboxAgent streamed run.` | `run_sandbox_agent.py` の直接出力 | SDK実行前のローカル準備情報です。 |
| `[agent] Sandbox calculator fixer` | `agent_updated_stream_event` | 実行中のAgentが `Sandbox calculator fixer` に切り替わったことを示します。 |
| `[model:text] ...` | `raw_response_event` の `ResponseTextDeltaEvent` | モデルが生成している本文の差分です。途中経過や最終回答の本文がここに出ます。 |
| `[model:tool_args] ...` | `raw_response_event` の `ResponseFunctionCallArgumentsDeltaEvent` | モデルがtool callに渡すargumentsを生成している途中の差分です。 |
| `[model:tool_args] completed for ...` | `response.output_item.done` | tool argumentsの出力が完了したことを示します。 |
| `[tool:call] exec_command` | `run_item_stream_event(tool_call_item)` | SDKがtool callを確定し、実行対象として扱い始めたことを示します。 |
| `[tool:call] apply_patch` | `run_item_stream_event(tool_call_item)` | sandbox内のファイル編集toolが呼ばれたことを示します。 |
| `[tool:output] ...` | `run_item_stream_event(tool_call_output_item)` | toolの実行結果です。shellの終了コード、標準出力、patch結果などが入ります。 |
| `[message:complete] N characters` | `run_item_stream_event(message_output_item)` | モデルのメッセージが完成したことを示します。本文そのものは直前の `[model:text]` に表示されています。 |
| `Stream complete.` | `StreamEventPrinter.finish()` | streaming eventの読み取りが終わったことを示します。 |
| `Exported final workspace to: ...` | `run_sandbox_agent.py` のfinally処理 | sandboxを閉じた後、最終workspaceをローカルへ展開したことを示します。 |
| `Final output:` | `run_sandbox_agent.py` | `streamed_run.final_output` を表示しています。 |

## 実行例の流れ

標準出力の例では、Agentは次の順番で作業しています。

```mermaid
sequenceDiagram
    autonumber
    actor User as ユーザー
    participant Agent as SandboxAgent / Model
    participant Printer as StreamEventPrinter
    participant Shell as exec_command
    participant Patch as apply_patch
    participant Repo as sandbox: repo/

    Agent-->>Printer: AGENTS.mdとテストを確認する本文
    Printer-->>User: [model:text] まず repo/AGENTS.md...

    Agent-->>Printer: cat AGENTS.md && cat tests/test_calculator.py のarguments
    Printer-->>User: [model:tool_args] cat AGENTS.md...
    Printer-->>User: [tool:call] exec_command
    Shell->>Repo: AGENTS.mdとtests/test_calculator.pyを読む
    Repo-->>Shell: ファイル内容
    Shell-->>Printer: tool output
    Printer-->>User: [tool:output] AGENTS.md とテスト内容

    Agent-->>Printer: pytest のarguments
    Printer-->>User: [tool:call] exec_command
    Shell->>Repo: pytest
    Repo-->>Shell: import error
    Shell-->>Printer: tool output
    Printer-->>User: [tool:output] collected 0 items / 1 error

    Agent-->>Printer: calculator.pyを読む本文とarguments
    Printer-->>User: [model:text] 原因は calculator...
    Shell->>Repo: cat calculator.py
    Repo-->>Shell: divide() が b == 0 で 0.0 を返している
    Shell-->>Printer: tool output

    Agent-->>Printer: import確認用pythonコマンド
    Shell->>Repo: python heredocでimport確認
    Repo-->>Shell: calculator.add(1, 2) == 3
    Shell-->>Printer: tool output

    Agent-->>Printer: repo/calculator.py のpatch
    Printer-->>User: [tool:call] apply_patch
    Patch->>Repo: divide() の b == 0 分岐を例外送出に変更
    Repo-->>Patch: Updated repo/calculator.py
    Patch-->>Printer: tool output

    Agent-->>Printer: python -m pytest -q のarguments
    Shell->>Repo: python -m pytest -q
    Repo-->>Shell: 3 passed
    Shell-->>Printer: tool output

    Agent-->>Printer: 最終回答本文
    Printer-->>User: [model:text] repo/calculator.pyを修正...
    Printer-->>User: [message:complete] ...
```

この例では、最初に `pytest` が実行されて import error になっています。その後、Agentは `AGENTS.md` に書かれた `python -m pytest -q` を使って再確認し、最終的に `3 passed` を確認しています。`pytest` の失敗は `StreamEventPrinter` の失敗ではなく、Agentが実行したshell commandの結果です。

## StreamEventPrinterがやっていること

`StreamEventPrinter` は、SDKのイベントを次のように標準出力へ写像します。

```mermaid
sequenceDiagram
    autonumber
    participant SDK as streamed_run.stream_events()
    participant Printer as StreamEventPrinter
    participant Stdout as 標準出力

    SDK-->>Printer: agent_updated_stream_event
    Printer-->>Stdout: [agent] {event.new_agent.name}

    SDK-->>Printer: raw_response_event(ResponseTextDeltaEvent)
    Printer-->>Stdout: [model:text] {data.delta}

    SDK-->>Printer: raw_response_event(ResponseFunctionCallArgumentsDeltaEvent)
    Printer-->>Stdout: [model:tool_args] {data.delta}

    SDK-->>Printer: raw_response_event(response.output_item.done)
    Printer-->>Stdout: [model:tool_args] completed for ...

    SDK-->>Printer: run_item_stream_event(tool_call_item)
    Printer-->>Stdout: [tool:call] {tool_name}

    SDK-->>Printer: run_item_stream_event(tool_call_output_item)
    Printer-->>Stdout: [tool:output] {shortened output}

    SDK-->>Printer: run_item_stream_event(message_output_item)
    Printer-->>Stdout: [message:complete] {message length} characters
```

重要なのは、`StreamEventPrinter` はイベントを発生させているのではなく、発生したイベントを読みやすく表示しているだけ、という点です。実際の処理は `Runner.run_streamed()`、SandboxAgent、モデル、sandbox tool群の間で進みます。

## 終了処理

`Stream complete.` の後は、モデルのstreaming event処理が終わった状態です。その後、`finally` でsandboxを閉じ、workspaceをexportします。

```mermaid
sequenceDiagram
    autonumber
    participant App as run_sandbox_agent.py
    participant Sandbox as Sandbox session
    participant Export as export_workspace()
    participant FS as artifacts/latest-workspace
    participant Client as UnixLocalSandboxClient

    App->>Sandbox: aclose()
    Sandbox-->>App: session cleanup
    App->>Export: export_workspace(sandbox, export_dir)
    Export->>Sandbox: persist_workspace()
    Sandbox-->>Export: workspace tar stream
    Export->>FS: 一時ディレクトリへ展開して置き換え
    Export-->>App: artifacts/latest-workspace
    App->>Client: delete(sandbox)
    Client-->>App: 一時workspace削除
    App-->>User: Final output
```

`Final output:` は、標準出力ログ全体の要約ではありません。`streamed_run.final_output`、つまりAgentが最後に返した最終回答だけを表示しています。
