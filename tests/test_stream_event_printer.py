from types import SimpleNamespace

from sandbox_agent.stream_event_printer import (
    StreamEventPrinter,
    _format_tool_call_arguments,
    _shorten,
    _tool_call_name,
)


def _item(raw_item: object) -> SimpleNamespace:
    # SDK の run item は raw_item 属性を持つため、最小の代替オブジェクトで表現する。
    return SimpleNamespace(raw_item=raw_item)


def test_tool_call_name_reads_dict_shape() -> None:
    # SDKイベントはdict形状で届くことがあるため、その取り出し方を確認する。
    assert _tool_call_name(_item({"name": "shell"})) == "shell"
    assert _tool_call_name(_item({"type": "function_call"})) == "function_call"
    assert _tool_call_name(_item({})) == "tool"


def test_tool_call_name_reads_attribute_shape() -> None:
    # SDKイベントは属性アクセス形状で届くこともあるため、両方に対応する。
    raw_item = SimpleNamespace(name="filesystem", type="tool")

    assert _tool_call_name(_item(raw_item)) == "filesystem"


def test_format_tool_call_arguments_pretty_prints_json() -> None:
    # JSON arguments はログで読みやすいように、キー順つきの整形済み文字列にする。
    formatted = _format_tool_call_arguments(
        _item({"arguments": '{"timeout": 5, "command": "pytest"}'})
    )

    assert formatted == '{\n  "command": "pytest",\n  "timeout": 5\n}'


def test_format_tool_call_arguments_returns_raw_text_for_invalid_json() -> None:
    # JSONとして壊れている場合でも、表示情報を失わないよう元の文字列を返す。
    assert _format_tool_call_arguments(_item({"arguments": "{invalid"})) == "{invalid"


def test_format_tool_call_arguments_ignores_missing_arguments() -> None:
    assert _format_tool_call_arguments(_item({})) is None


def test_shorten_returns_original_text_when_under_limit() -> None:
    assert _shorten("short", limit=10) == "short"


def test_shorten_truncates_text_when_over_limit() -> None:
    assert _shorten("abcdef", limit=3) == "abc..."


def test_print_tool_call_item_outputs_name_and_arguments(
    capsys,
) -> None:
    printer = StreamEventPrinter()

    # tool call開始イベントでは、tool名とargumentsを標準出力へ表示する。
    printer.print_tool_call_item(
        _item({"name": "shell", "arguments": '{"command": "pytest"}'})
    )

    output = capsys.readouterr().out
    assert "[tool:call] shell" in output
    assert '"command": "pytest"' in output
    assert printer.active_tool_call == "shell"
