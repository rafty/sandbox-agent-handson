from pathlib import Path

import pytest

from sandbox_agent import run_sandbox_agent as subject


def test_parse_run_options_uses_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    # --model 未指定時は環境変数 OPENAI_SANDBOX_MODEL を既定値として使う。
    monkeypatch.setenv("OPENAI_SANDBOX_MODEL", "model-from-env")

    options = subject.parse_run_options([])

    assert options == subject.RunOptions(
        model="model-from-env",
        export_dir=Path("artifacts/latest-workspace"),
        snapshot_dir=Path("artifacts/snapshots"),
        max_turns=subject.DEFAULT_MAX_TURNS,
    )


def test_parse_run_options_uses_command_line_values() -> None:
    # CLIで指定した値は、RunOptions の Path/int として扱える形に変換される。
    options = subject.parse_run_options(
        [
            "--model",
            "model-from-cli",
            "--export-dir",
            "out",
            "--snapshot-dir",
            "snapshots",
            "--max-turns",
            "3",
        ]
    )

    assert options == subject.RunOptions(
        model="model-from-cli",
        export_dir=Path("out"),
        snapshot_dir=Path("snapshots"),
        max_turns=3,
    )


def test_openai_api_key_is_set(monkeypatch: pytest.MonkeyPatch) -> None:
    # 実環境の API キー有無に左右されないよう、テスト内で環境変数を制御する。
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert subject.openai_api_key_is_set() is False

    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    assert subject.openai_api_key_is_set() is True


def test_print_missing_api_key_message(capsys: pytest.CaptureFixture[str]) -> None:
    subject.print_missing_api_key_message()

    output = capsys.readouterr().out
    assert "OPENAI_API_KEY is not set" in output
    assert "Please set the OPENAI_API_KEY" in output


def test_run_sandbox_agent_with_options_delegates_to_async_runner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}

    # 本物の SandboxAgent は起動せず、async runner に渡される引数だけを検証する。
    async def fake_run_sandbox_agent_streamed(**kwargs: object) -> str:
        captured.update(kwargs)
        return "final result"

    monkeypatch.setattr(
        subject,
        "run_sandbox_agent_streamed",
        fake_run_sandbox_agent_streamed,
    )

    options = subject.RunOptions(
        model="test-model",
        export_dir=Path("out"),
        snapshot_dir=Path("snapshots"),
        max_turns=7,
    )

    assert subject.run_sandbox_agent_with_options(options) == "final result"
    assert captured == {
        "model": "test-model",
        "export_dir": Path("out"),
        "snapshot_dir": Path("snapshots"),
        "max_turns": 7,
    }


def test_main_skips_run_when_api_key_is_missing(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # API キーが無い場合は、Agent実行関数を呼ばずに案内メッセージだけ出す。
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    def fail_if_called(options: subject.RunOptions) -> str:
        raise AssertionError("run_sandbox_agent_with_options should not be called")

    monkeypatch.setattr(subject, "run_sandbox_agent_with_options", fail_if_called)

    subject.main([])

    output = capsys.readouterr().out
    assert "OPENAI_API_KEY is not set" in output


def test_main_prints_final_output_when_api_key_is_set(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # API キーがある場合の main() は、実行結果を最終出力として表示する。
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(
        subject,
        "run_sandbox_agent_with_options",
        lambda options: f"done with {options.model}",
    )

    subject.main(["--model", "test-model"])

    output = capsys.readouterr().out
    assert "Final output:" in output
    assert "done with test-model" in output
