"""Tests for URL path-element targeting in patch_content (Local REST API 5.x).

Local REST API 5.x rejects header-based targeting (Target-Type/Target) on
PATCH with error 40084 unless 'Markdown-Patch-Version: 1' is sent, and drops
that form in 6.0. The target is therefore addressed in the URL.
"""

import json
from unittest.mock import MagicMock, patch

import requests

from mcp_obsidian.obsidian import Obsidian


def _make_obsidian():
    return Obsidian(api_key="test-key", protocol="http", host="localhost", port=27123)


def _ok_response():
    resp = MagicMock()
    resp.raise_for_status.return_value = None
    return resp


def _call(target_type, target, content="x", operation="append"):
    api = _make_obsidian()
    with patch("mcp_obsidian.obsidian.requests.patch", return_value=_ok_response()) as mock_patch:
        api.patch_content("dir/f.md", operation, target_type, target, content)
        return mock_patch.call_args


def test_heading_path_is_split_into_url_segments():
    call = _call("heading", "Outer::Inner Part")
    assert call.args[0] == "http://localhost:27123/vault/dir/f.md/heading/Outer/Inner%20Part"


def test_heading_segment_with_slash_stays_one_segment():
    call = _call("heading", "Outer::TODO/DONE")
    assert call.args[0].endswith("/heading/Outer/TODO%2FDONE")


def test_no_header_based_targeting_is_sent():
    headers = _call("heading", "A::B").kwargs["headers"]
    assert "Target" not in headers
    assert "Target-Type" not in headers
    assert headers["Operation"] == "append"
    assert headers["Content-Type"] == "text/markdown"


def test_block_target_in_url():
    call = _call("block", "abc123")
    assert call.args[0].endswith("/vault/dir/f.md/block/abc123")
    assert call.kwargs["headers"]["Content-Type"] == "text/markdown"


def test_frontmatter_plain_text_is_sent_as_json_string():
    call = _call("frontmatter", "aktualisiert", content="2026-12-07", operation="replace")
    assert call.args[0].endswith("/vault/dir/f.md/frontmatter/aktualisiert")
    assert call.kwargs["headers"]["Content-Type"] == "application/json"
    assert json.loads(call.kwargs["data"].decode("utf-8")) == "2026-12-07"


def test_frontmatter_json_value_keeps_its_type():
    call = _call("frontmatter", "tags", content='["a", "b"]', operation="replace")
    assert json.loads(call.kwargs["data"].decode("utf-8")) == ["a", "b"]
    call = _call("frontmatter", "count", content="3", operation="replace")
    assert json.loads(call.kwargs["data"].decode("utf-8")) == 3


def test_frontmatter_non_ascii_string_is_utf8():
    call = _call("frontmatter", "titel", content="Größe", operation="replace")
    assert call.kwargs["data"] == '"Größe"'.encode("utf-8")


def test_bare_heading_autoqualifies_on_40400():
    """5.x answers an unresolvable heading with 40400 instead of 40080."""
    api = _make_obsidian()
    resp = requests.Response()
    resp.status_code = 404
    resp._content = b'{"errorCode": 40400, "message": "could not resolve heading target"}'
    fail_resp = MagicMock()
    fail_resp.raise_for_status.side_effect = requests.HTTPError(response=resp)

    with patch("mcp_obsidian.obsidian.requests.patch", side_effect=[fail_resp, _ok_response()]) as mock_patch, \
         patch.object(api, "get_file_contents", return_value="# Doc\n\n## Section\n\nbody\n"):
        api.patch_content("f.md", "append", "heading", "Section", "x")

    assert mock_patch.call_count == 2
    assert mock_patch.call_args_list[1].args[0].endswith("/vault/f.md/heading/Doc/Section")


def test_heading_levels_in_content_are_sent_unchanged():
    """The plugin resolves levels relative to the target, so we must not alter them."""
    call = _call("heading", "Outer::Inner", content="# Child\n\ntext\n")
    assert call.kwargs["data"] == b"# Child\n\ntext\n"
