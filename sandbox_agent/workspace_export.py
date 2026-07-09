from __future__ import annotations

import shutil
import tarfile
from pathlib import Path

from agents.sandbox.session.base_sandbox_session import BaseSandboxSession


async def export_workspace(session: BaseSandboxSession, output_dir: Path) -> Path:
    """sandbox 内の最終 workspace をローカルディレクトリへ展開する。"""
    # sandbox session から workspace 全体を tar stream として取得する。
    archive = await session.persist_workspace()

    # 途中失敗で既存の export 結果を壊さないよう、一時ディレクトリへ先に展開する。
    temp_dir = output_dir.with_name(f".{output_dir.name}.tmp")

    if temp_dir.exists():
        shutil.rmtree(temp_dir)
    temp_dir.mkdir(parents=True)

    try:
        # SDK 側が返した archive を展開し、Python の安全な data filter を使う。
        with tarfile.open(fileobj=archive, mode="r:*") as tar:
            tar.extractall(temp_dir, filter="data")

        # 展開が成功した場合だけ、古い出力先を新しい内容で置き換える。
        if output_dir.exists():
            shutil.rmtree(output_dir)
        temp_dir.replace(output_dir)
    except BaseException:
        # 失敗時は一時ディレクトリを消し、既存の output_dir は可能な限り残す。
        if temp_dir.exists():
            shutil.rmtree(temp_dir)
        raise
    finally:
        # persist_workspace() が返した file-like object を確実に閉じる。
        archive.close()

    return output_dir
