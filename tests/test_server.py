import asyncio
import threading
from collections.abc import Awaitable
from typing import TypeVar
from unittest.mock import MagicMock, patch

import pytest
from mcp.types import TextContent

from mcp_obsidian import server


T = TypeVar("T")


async def _await(awaitable: Awaitable[T]) -> T:
    return await awaitable


def _run(awaitable: Awaitable[T]) -> T:
    return asyncio.run(_await(awaitable))


def test_registered_tools_include_expected_new_and_existing_tools():
    names = {tool.name for tool in _run(server.list_tools())}

    assert {
        "obsidian_list_files_in_vault",
        "obsidian_get_file_contents",
        "obsidian_simple_search",
        "obsidian_patch_content",
        "obsidian_put_content",
        "obsidian_search_by_tag",
        "obsidian_get_frontmatter",
        "obsidian_get_recent_changes",
    }.issubset(names)


def test_get_tool_handler_returns_none_for_unknown_tool():
    assert server.get_tool_handler("missing") is None


def test_call_tool_rejects_non_dict_arguments():
    with pytest.raises(RuntimeError, match="arguments must be dictionary"):
        _run(server.call_tool("anything", None))


def test_call_tool_rejects_unknown_tool():
    with pytest.raises(ValueError, match="Unknown tool"):
        _run(server.call_tool("missing", {}))


def test_call_tool_dispatches_to_handler():
    handler = MagicMock()
    handler.run_tool.return_value = [TextContent(type="text", text="ok")]

    with patch("mcp_obsidian.server.get_tool_handler", return_value=handler):
        result = _run(server.call_tool("tool", {"a": 1}))

    handler.run_tool.assert_called_once_with({"a": 1})
    assert result == [TextContent(type="text", text="ok")]


def test_call_tool_wraps_handler_exception():
    handler = MagicMock()
    handler.run_tool.side_effect = RuntimeError("bad args")

    with patch("mcp_obsidian.server.get_tool_handler", return_value=handler):
        with pytest.raises(RuntimeError, match="Caught Exception. Error: bad args"):
            _run(server.call_tool("tool", {}))


def test_call_tool_does_not_block_event_loop():
    started, release = threading.Event(), threading.Event()
    released = []

    def slow_tool(_arguments):
        started.set()
        # Times out if the event loop is stuck until this returns.
        released.append(release.wait(2))
        return []

    handler = MagicMock()
    handler.run_tool.side_effect = slow_tool

    async def scenario():
        call = asyncio.create_task(server.call_tool("tool", {}))
        while not started.is_set():
            await asyncio.sleep(0.01)
        release.set()
        await call

    with patch("mcp_obsidian.server.get_tool_handler", return_value=handler):
        _run(scenario())

    assert released == [True]
