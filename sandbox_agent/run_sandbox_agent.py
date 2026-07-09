from __future__ import annotations

import argparse
import asyncio
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from agents import Runner
from agents.exceptions import MaxTurnsExceeded
from agents.sandbox import LocalSnapshotSpec
from agents.sandbox.sandboxes.unix_local import (
    UnixLocalSandboxClient,
    UnixLocalSandboxClientOptions,
)

from .build_agent import (
    DEFAULT_SANDBOX_MODEL,
    build_manifest,
    build_run_config_for_session,
    build_sandbox_agent,
)
from .stream_event_printer import StreamEventPrinter
from .workspace_export import export_workspace


PROMPT = """
`repo/`にある計算機(calculator)のTestを実行し、失敗を修正してください。
"""
DEFAULT_MAX_TURNS = 20


@dataclass(frozen=True)
class RunOptions:
    """SandboxAgent 実行に必要なCLIオプションをまとめて保持する。"""

    model: str
    export_dir: Path
    snapshot_dir: Path
    max_turns: int


async def close_export_delete(
    client: UnixLocalSandboxClient,
    sandbox: Any,
    *,
    export_dir: Path,
) -> Path | None:
    try:
        await sandbox.aclose()
    finally:
        try:
            exported = await export_workspace(sandbox, export_dir)
            print(f"\nExported final workspace to: {exported}")
        except Exception as exc:
            exported = None
            print(f"\nWorkspace export failed: {exc}")
        await client.delete(sandbox)
    return exported


async def run_sandbox_agent_streamed(
    *,
    model: str,
    export_dir: Path,
    snapshot_dir: Path,
    max_turns: int = DEFAULT_MAX_TURNS,
) -> str:

    if not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("OPENAI_API_KEY is required to run the SandboxAgent demo.")

    # --------------------------------------------------
    # Client create Sandbox
    client = UnixLocalSandboxClient()
    sandbox = await client.create(
        manifest=build_manifest(),
        options=UnixLocalSandboxClientOptions(),
        snapshot=LocalSnapshotSpec(base_path=snapshot_dir),
    )

    print("Starting SandboxAgent streamed run.")
    print("Runtime: UnixLocal SandboxRunConfig")
    print("Workspace entry: repo/")
    print(f"Sandbox workspace root: {sandbox.state.manifest.root}")
    print(f"Local export target: {export_dir}")
    print("Prompt:")
    print(PROMPT.strip())
    print()

    try:
        # -----------------------------------------------------
        # Run Sandbox Agent
        streamed_run = Runner.run_streamed(
            build_sandbox_agent(model=model),
            PROMPT,
            run_config=build_run_config_for_session(sandbox),
            max_turns=max_turns,
        )

        event_printer = StreamEventPrinter()

        # streamed_run からイベントを順番に受け取り、表示処理は StreamEventPrinter に任せる。
        async for event in streamed_run.stream_events():
            event_printer.handle_event(event)

        # 最後に、開いたままの本文表示を閉じて完了メッセージを出す。
        event_printer.finish()

        return str(streamed_run.final_output)

    except MaxTurnsExceeded:
        print(f"\n Max turns reached: max_turns={max_turns}.")
        print(" Closing and exporting the workspace for inspection.")
        raise

    finally:
        # 成否にかかわらず、sandbox を閉じて workspace を export する。
        exported = await close_export_delete(
            client,
            sandbox,
            export_dir=export_dir,
        )
        if exported is not None:
            print(
                "Inspect generated memory with: "
                f"find {exported / 'memories'} -maxdepth 2 -type f"
            )


def build_argument_parser() -> argparse.ArgumentParser:
    """run_agent.py が受け付けるコマンドライン引数を定義する。"""

    parser = argparse.ArgumentParser(description="Run SandboxAgent.")
    parser.add_argument(
        "--model",
        default=os.environ.get("OPENAI_SANDBOX_MODEL", DEFAULT_SANDBOX_MODEL),
        help="Model for the SandboxAgent. Use a GPT-5.4 family model for custom tool support.",
    )
    parser.add_argument(
        "--export-dir",
        type=Path,
        default=Path("artifacts/latest-workspace"),
    )
    parser.add_argument(
        "--snapshot-dir",
        type=Path,
        default=Path("artifacts/snapshots"),
    )
    parser.add_argument(
        "--max-turns",
        type=int,
        default=DEFAULT_MAX_TURNS,
        help="Maximum SDK turns before stopping and exporting the workspace.",
    )
    return parser


def parse_run_options(argv: list[str] | None = None) -> RunOptions:
    """コマンドライン引数を解析し、実行用の設定値へ変換する。"""

    args = build_argument_parser().parse_args(argv)
    return RunOptions(
        model=args.model,
        export_dir=args.export_dir,
        snapshot_dir=args.snapshot_dir,
        max_turns=args.max_turns,
    )


def openai_api_key_is_set() -> bool:
    """OpenAI API を使う実行に必要な環境変数が設定済みか確認する。"""

    return bool(os.getenv("OPENAI_API_KEY"))


def print_missing_api_key_message() -> None:
    """APIキー未設定で実行をスキップする場合の案内を表示する。"""

    print("Skipping API-backed SandboxAgent demo: OPENAI_API_KEY is not set.")
    print("Please set the OPENAI_API_KEY and run it again.")


def run_sandbox_agent_with_options(options: RunOptions) -> str:
    """asyncio.run()でSandboxAgentの非同期実行を開始し、完了まで待つ。"""

    return asyncio.run(
        run_sandbox_agent_streamed(
            model=options.model,
            export_dir=options.export_dir,
            snapshot_dir=options.snapshot_dir,
            max_turns=options.max_turns,
        )
    )


def print_final_output(final_output: str) -> None:
    """SandboxAgent の最終出力を見出し付きで表示する。"""

    print("\nFinal output:")
    print(final_output)


def main(argv: list[str] | None = None) -> None:
    """CLIの入口として、引数解析から最終出力表示までを実行する。"""

    options = parse_run_options(argv)

    if not openai_api_key_is_set():
        print_missing_api_key_message()
        return

    final_output = run_sandbox_agent_with_options(options)
    print_final_output(final_output)


if __name__ == "__main__":
    main()
