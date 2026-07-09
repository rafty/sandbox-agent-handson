from __future__ import annotations

from typing import Any
import json
from openai.types.responses import ResponseFunctionCallArgumentsDeltaEvent, ResponseTextDeltaEvent
from agents.items import ItemHelpers

def _tool_call_name(item: Any) -> str:
    """run item から表示用の tool 名を取り出す。"""
    raw_item = item.raw_item

    # SDK のイベント形状に合わせ、dict と属性アクセスの両方に対応する。
    if isinstance(raw_item, dict):
        return str(raw_item.get("name") or raw_item.get("type") or "tool")
    return str(getattr(raw_item, "name", None) or getattr(raw_item, "type", None) or "tool")


def _format_tool_call_arguments(item: Any) -> str | None:
    """tool call の arguments を、表示しやすい文字列に整形する。"""
    raw_item = item.raw_item
    arguments = raw_item.get("arguments") if isinstance(raw_item, dict) else getattr(raw_item, "arguments", None)
    if not isinstance(arguments, str) or not arguments:
        return None

    # JSON 文字列として読める場合はインデント付きで表示し、読めない場合は元の文字列を使う。
    try:
        return json.dumps(json.loads(arguments), indent=2, sort_keys=True)
    except json.JSONDecodeError:
        return arguments


def _shorten(value: object, *, limit: int = 500) -> str:
    """長すぎる tool output を標準出力向けに短縮する。"""
    text = str(value)
    return text if len(text) <= limit else f"{text[:limit]}..."


class StreamEventPrinter:
    """SandboxAgent のストリーミングイベントを見やすく標準出力へ表示する。"""

    def __init__(self) -> None:
        # モデル本文を出力中かどうか。
        # True の間は、改行せずに delta を連続表示する。
        self.text_open = False

        # 現在出力中の tool call 名。
        # tool arguments の delta を表示している間だけ値を持つ。
        self.active_tool_call: str | None = None

    def close_text_block_if_needed(self) -> None:
        """モデル本文の出力中であれば、改行して本文ブロックを閉じる。"""
        if self.text_open:
            print()
            self.text_open = False

    def print_agent_update(self, event) -> None:
        """Agent が切り替わったイベントを表示する。"""
        self.close_text_block_if_needed()
        print(f"[agent] {event.new_agent.name}")

    def print_text_delta(self, data: ResponseTextDeltaEvent) -> None:
        """モデル本文の差分テキストを表示する。"""
        if not self.text_open:
            print("[model:text] ", end="", flush=True)
            self.text_open = True

        print(data.delta, end="", flush=True)

    def print_tool_arguments_delta(
        self,
        data: ResponseFunctionCallArgumentsDeltaEvent,
    ) -> None:
        """tool call に渡される arguments の差分を表示する。"""
        self.close_text_block_if_needed()

        if self.active_tool_call is None:
            # tool 名がまだ分からない場合の暫定名。
            # 後続の tool_call_item で正式な tool 名が分かることがある。
            self.active_tool_call = "tool"
            print("[model:tool_args] ", end="", flush=True)

        print(data.delta, end="", flush=True)

    def finish_tool_arguments_if_needed(self, data) -> None:
        """tool arguments の出力完了イベントであれば、完了メッセージを表示する。"""
        is_output_item_done = (
            getattr(data, "type", None) == "response.output_item.done"
        )

        if is_output_item_done and self.active_tool_call:
            print()
            print(f"[model:tool_args] completed for {self.active_tool_call}")
            self.active_tool_call = None

    def print_tool_call_item(self, item) -> None:
        """tool call の開始イベントを表示する。"""
        self.close_text_block_if_needed()

        tool_name = _tool_call_name(item)
        self.active_tool_call = tool_name

        print(f"[tool:call] {tool_name}")

        arguments = _format_tool_call_arguments(item)
        if arguments:
            print(arguments)

    def print_tool_call_output_item(self, item) -> None:
        """tool call の出力結果を短く表示する。"""
        self.close_text_block_if_needed()
        print(f"[tool:output] {_shorten(item.output)}")

    def print_message_output_item(self, item) -> None:
        """最終メッセージが完成したことを表示する。"""
        self.close_text_block_if_needed()

        message = ItemHelpers.text_message_output(item)
        print(f"[message:complete] {len(message)} characters")

    def print_unknown_run_item_event(self, event) -> None:
        """想定外または未対応の run item event を表示する。"""
        self.close_text_block_if_needed()
        print(f"[event:{event.name}] item_type={event.item.type}")

    def handle_raw_response_event(self, event) -> None:
        """raw_response_event を種類ごとに処理する。"""
        data = event.data

        if isinstance(data, ResponseTextDeltaEvent):
            self.print_text_delta(data)
            return

        if isinstance(data, ResponseFunctionCallArgumentsDeltaEvent):
            self.print_tool_arguments_delta(data)
            return

        self.close_text_block_if_needed()
        self.finish_tool_arguments_if_needed(data)

    def handle_run_item_stream_event(self, event) -> None:
        """run_item_stream_event を item type ごとに処理する。"""
        item = event.item

        if item.type == "tool_call_item":
            self.print_tool_call_item(item)
        elif item.type == "tool_call_output_item":
            self.print_tool_call_output_item(item)
        elif item.type == "message_output_item":
            self.print_message_output_item(item)
        else:
            self.print_unknown_run_item_event(event)

    def handle_event(self, event) -> None:
        """ストリーミングイベントを1件処理する。"""
        if event.type == "agent_updated_stream_event":
            self.print_agent_update(event)
            return

        if event.type == "raw_response_event":
            self.handle_raw_response_event(event)
            return

        if event.type == "run_item_stream_event":
            self.handle_run_item_stream_event(event)
            return

        # ここに来るイベントは、このデモでは表示対象外。
        self.close_text_block_if_needed()

    def finish(self) -> None:
        """ストリーム終了時の表示を整える。"""
        self.close_text_block_if_needed()
        print("\n Stream complete.")
