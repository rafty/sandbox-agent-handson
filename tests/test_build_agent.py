from sandbox_agent.build_agent import (
    DEFAULT_SANDBOX_MODEL,
    build_manifest,
    build_memory_capability,
    build_sandbox_agent,
)


def test_build_manifest_includes_repo_and_memories() -> None:
    manifest = build_manifest()

    # Agent に渡す workspace は、修正対象の repo と長期記憶用の memories だけにする。
    assert set(manifest.entries) == {"repo", "memories"}

    # repo/ には buggy-calculator/ の最小構成がそのまま入る。
    repo = manifest.entries["repo"]
    assert set(repo.children) == {"AGENTS.md", "calculator.py", "tests"}
    assert set(repo.children["tests"].children) == {"test_calculator.py"}

    # memories/ は Memory capability が読み書きする既定ファイルを持つ。
    memories = manifest.entries["memories"]
    assert set(memories.children) == {"MEMORY.md", "memory_summary.md"}


def test_build_memory_capability_uses_expected_layout() -> None:
    memory = build_memory_capability(model="test-model")

    # Memory の保存先は sandbox workspace 内の memories/ と sessions/ に固定する。
    assert memory.layout.memories_dir == "memories"
    assert memory.layout.sessions_dir == "sessions"
    # テストでは実モデルを使わず、指定したモデル名が設定へ伝わることだけを見る。
    assert memory.read.live_update is True
    assert memory.generate.phase_one_model == "test-model"
    assert memory.generate.phase_two_model == "test-model"
    # Memory writer はSDK内の英語プロンプトで動くため、apply_patch用のパス制約を英語で渡す。
    assert "memories/MEMORY.md" in memory.generate.extra_prompt
    assert "../memories/MEMORY.md" in memory.generate.extra_prompt


def test_build_sandbox_agent_uses_requested_model() -> None:
    agent = build_sandbox_agent(model="test-model")

    # Agent の識別情報、モデル、manifest、capability 構成が期待通りに組み立つことを確認する。
    assert agent.name == "Sandbox calculator fixer"
    assert agent.model == "test-model"
    assert agent.default_manifest.entries.keys() == {"repo", "memories"}
    assert len(agent.capabilities) == 4


def test_build_sandbox_agent_instructs_workspace_relative_edit_paths() -> None:
    agent = build_sandbox_agent(model="test-model")

    # apply_patch は shell の workdir ではなく workspace root 基準で動くため、repo/ prefix を明示する。
    assert "shellのworkdirではなくsandbox workspace root基準" in agent.instructions
    assert "repo/calculator.py" in agent.instructions


def test_build_sandbox_agent_instructs_agent_md_test_command() -> None:
    agent = build_sandbox_agent(model="test-model")

    # plain pytest ではなく、repo/AGENTS.md に書かれた検証コマンドを使う前提を固定する。
    assert "repo/AGENTS.mdに記載されたコマンド" in agent.instructions


def test_default_model_is_configured() -> None:
    assert DEFAULT_SANDBOX_MODEL == "gpt-5.4-mini"
