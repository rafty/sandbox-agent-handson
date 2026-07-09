import asyncio
import io
import tarfile
from pathlib import Path

import pytest

from sandbox_agent.workspace_export import export_workspace


class FakeSession:
    # export_workspace() が必要とする persist_workspace() だけを持つテスト用session。

    def __init__(self, archive: io.BytesIO) -> None:
        self.archive = archive

    async def persist_workspace(self) -> io.BytesIO:
        return self.archive


def _archive_with_files(files: dict[str, str]) -> io.BytesIO:
    # session.persist_workspace() が返す tar stream をテスト内で作る。
    archive = io.BytesIO()

    with tarfile.open(fileobj=archive, mode="w") as tar:
        for name, text in files.items():
            content = text.encode()
            info = tarfile.TarInfo(name)
            info.size = len(content)
            tar.addfile(info, io.BytesIO(content))

    archive.seek(0)
    return archive


def test_export_workspace_extracts_archive_and_replaces_output_dir(
    tmp_path: Path,
) -> None:
    # 既存の出力先がある場合でも、展開成功後に新しいworkspaceで置き換える。
    output_dir = tmp_path / "workspace"
    output_dir.mkdir()
    (output_dir / "old.txt").write_text("old")

    session = FakeSession(
        _archive_with_files(
            {
                "repo/calculator.py": "fixed",
                "memories/MEMORY.md": "# Memory",
            }
        )
    )

    result = asyncio.run(export_workspace(session, output_dir))

    assert result == output_dir
    assert (output_dir / "repo" / "calculator.py").read_text() == "fixed"
    assert (output_dir / "memories" / "MEMORY.md").read_text() == "# Memory"
    assert not (output_dir / "old.txt").exists()
    assert not (tmp_path / ".workspace.tmp").exists()
    assert session.archive.closed


def test_export_workspace_keeps_existing_output_when_extract_fails(
    tmp_path: Path,
) -> None:
    # 展開に失敗した場合は、既存の出力先を壊さず一時ディレクトリだけ片付ける。
    output_dir = tmp_path / "workspace"
    output_dir.mkdir()
    (output_dir / "old.txt").write_text("old")
    session = FakeSession(io.BytesIO(b"not a tar archive"))

    with pytest.raises(tarfile.TarError):
        asyncio.run(export_workspace(session, output_dir))

    assert (output_dir / "old.txt").read_text() == "old"
    assert not (tmp_path / ".workspace.tmp").exists()
    assert session.archive.closed
