from __future__ import annotations

import argparse
import asyncio
# import json
import os
from pathlib import Path
from typing import Any

# from openai.types.responses import ResponseFunctionCallArgumentsDeltaEvent, ResponseTextDeltaEvent

from agents import Runner
from agents.exceptions import MaxTurnsExceeded
# from agents.items import ItemHelpers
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


# async def run_demo(
#     *,
#     model: str,
#     export_dir: Path,
#     snapshot_dir: Path,
#     max_turns: int = DEFAULT_MAX_TURNS,
# ) -> str:
#     if not os.getenv("OPENAI_API_KEY"):
#         raise RuntimeError("OPENAI_API_KEY is required to run the SandboxAgent demo.")
#
#     client = UnixLocalSandboxClient()
#     sandbox = await client.create(
#         manifest=build_manifest(),
#         options=UnixLocalSandboxClientOptions(),
#         snapshot=LocalSnapshotSpec(base_path=snapshot_dir),
#     )
#     try:
#         result = await Runner.run(
#             build_sandbox_agent(model=model),
#             PROMPT,
#             run_config=build_run_config_for_session(sandbox),
#             max_turns=max_turns,
#         )
#         return str(result.final_output)
#     except MaxTurnsExceeded:
#         print(f"\n Max turns reached: max_turns={max_turns}.")
#         print(" Closing and exporting the workspace for inspection.")
#         raise
#     finally:
#         await close_export_delete(client, sandbox, export_dir=export_dir)


# def _tool_call_name(item: Any) -> str:
#     raw_item = item.raw_item
#     if isinstance(raw_item, dict):
#         return str(raw_item.get("name") or raw_item.get("type") or "tool")
#     return str(getattr(raw_item, "name", None) or getattr(raw_item, "type", None) or "tool")
#
#
# def _format_tool_call_arguments(item: Any) -> str | None:
#     raw_item = item.raw_item
#     arguments = raw_item.get("arguments") if isinstance(raw_item, dict) else getattr(raw_item, "arguments", None)
#     if not isinstance(arguments, str) or not arguments:
#         return None
#     try:
#         return json.dumps(json.loads(arguments), indent=2, sort_keys=True)
#     except json.JSONDecodeError:
#         return arguments
#
#
# def _shorten(value: object, *, limit: int = 500) -> str:
#     text = str(value)
#     return text if len(text) <= limit else f"{text[:limit]}..."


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
            print(f"Inspect generated memory with: find {exported / 'memories'} -maxdepth 2 -type f")

def main(argv: list[str] | None = None) -> None:

    # コマンドライン引数対応
    parser = argparse.ArgumentParser(description="Run SandboxAgent.")
    parser.add_argument(
        "--model",
        default=os.environ.get("OPENAI_SANDBOX_MODEL", DEFAULT_SANDBOX_MODEL),
        help="Model for the SandboxAgent. Use a GPT-5.4 family model for custom tool support.",
    )
    parser.add_argument("--export-dir", default="artifacts/latest-workspace")
    parser.add_argument("--snapshot-dir", default="artifacts/snapshots")
    parser.add_argument(
        "--max-turns",
        type=int,
        default=DEFAULT_MAX_TURNS,
        help="Maximum SDK turns before stopping and exporting the workspace.",
    )
    args = parser.parse_args(argv)

    # OPENAI API KEY
    if not os.getenv("OPENAI_API_KEY"):
        print("Skipping API-backed SandboxAgent demo: OPENAI_API_KEY is not set.")
        print(
            "Set OPENAI_API_KEY, then rerun to create a UnixLocal sandbox and "
            "execute the Lab 03 debugging task."
        )
        return

    # Run Agent
    final_output = asyncio.run(
        run_sandbox_agent_streamed(
            model=args.model,
            export_dir=Path(args.export_dir),
            snapshot_dir=Path(args.snapshot_dir),
            max_turns=args.max_turns,
        )
    )
    print("\nFinal output:")
    print(final_output)


if __name__ == "__main__":
    main()
