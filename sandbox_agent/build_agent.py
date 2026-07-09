from __future__ import annotations

import sys
from pathlib import Path

from agents import RunConfig
from agents.sandbox import (
    Manifest,
    MemoryGenerateConfig,
    MemoryLayoutConfig,
    MemoryReadConfig,
    SandboxPathGrant,
    SandboxAgent,
)
from agents.sandbox.capabilities import Filesystem, Memory, Shell, Skills
from agents.sandbox.entries import Dir, File
from agents.sandbox.sandboxes.unix_local import UnixLocalSandboxClient, UnixLocalSandboxClientOptions
from agents.sandbox.session.base_sandbox_session import BaseSandboxSession
from agents.run_config import SandboxRunConfig


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SANDBOX_MODEL = "gpt-5.4-mini"
MEMORY_EXTRA_PROMPT = (
    "将来の実行に役立つ、長期的に再利用できる記憶だけを書いてください。"
    "対象は、安定したリポジトリ規約、検証済みの判断、環境上の制約、"
    "成功またはブロックされた検証コマンドです。"
    "現在のタスクプロンプト、Agent instructions、AGENTS.md、SKILL.md を"
    "そのまま再掲しないでください。ただし、将来の Agent がそれらをどう使うべきか"
    "について安定した教訓が得られた場合は記録してかまいません。"
    "長期的に残すべき教訓がない場合は、memory の変更を最小限にしてください。"
    "memory artifact を編集するときは、memories/MEMORY.md や "
    "memories/memory_summary.md のように、memories/ 配下の workspace-relative path "
    "だけを使ってください。絶対パスや ../ を含むパスは使わないでください。"
)


def _file(path: Path) -> File:
    return File(content=path.read_bytes())


def _directory(path: Path) -> Dir:
    children = {
        child.name: _directory(child) if child.is_dir() else _file(child)
        for child in sorted(path.iterdir())
        if child.name not in {"__pycache__", ".pytest_cache"}
    }
    return Dir(children=children)


def _host_python_grants() -> tuple[SandboxPathGrant, ...]:
    venv_root = Path(sys.prefix)
    if venv_root == Path(sys.base_prefix) or not (venv_root / "pyvenv.cfg").exists():
        return ()
    return (
        SandboxPathGrant(
            path=venv_root,
            read_only=True,
            description="Allow UnixLocal sandbox commands to read the active Python virtualenv.",
        ),
    )


def build_manifest() -> Manifest:
    return Manifest(
        entries={
            "repo": _directory(ROOT / "buggy-calculator"),
            "memories": _directory(ROOT / "memories"),
        },
        extra_path_grants=_host_python_grants(),
    )


def build_memory_capability(model: str = DEFAULT_SANDBOX_MODEL) -> Memory:
    return Memory(
        layout=MemoryLayoutConfig(memories_dir="memories", sessions_dir="sessions"),
        read=MemoryReadConfig(live_update=True),
        generate=MemoryGenerateConfig(
            phase_one_model=model,
            phase_two_model=model,
            extra_prompt=MEMORY_EXTRA_PROMPT,
        ),
    )


def build_sandbox_agent(model: str = DEFAULT_SANDBOX_MODEL) -> SandboxAgent:
    return SandboxAgent(
        name="Sandbox calculator fixer",
        instructions=(
            "Workspaceを確認し、repo/AGENTS.md を読み、repo/ からTestを実行してください。"
            "テストの失敗を修正する場合は、debug-failing-tests skillを使用してください。"
            "テストが合格したら作業を中止し、結果を要約してください。"
        ),
        model=model,
        default_manifest=build_manifest(),
        capabilities=[
            Filesystem(),
            Shell(),
            Skills(from_=_directory(ROOT / "skills")),
            build_memory_capability(model=model),
        ],
    )


# def build_unix_local_sandbox_run_config() -> RunConfig:
#     """Build a RunConfig that runs the SandboxAgent through UnixLocal."""
#     return RunConfig(
#         workflow_name="sandboxagent-unix-local",
#         sandbox=SandboxRunConfig(
#             client=UnixLocalSandboxClient(),
#             options=UnixLocalSandboxClientOptions(),
#             manifest=build_manifest(),
#         ),
#     )


def build_run_config_for_session(session: BaseSandboxSession) -> RunConfig:
    return RunConfig(
        workflow_name="sandboxagent-unix-local-live-session",
        trace_metadata={
            "app_name": "openai-sandbox-agent",
            "workspace_entry": "repo",
            "memory_dir": "memories",
        },
        sandbox=SandboxRunConfig(session=session),
    )
