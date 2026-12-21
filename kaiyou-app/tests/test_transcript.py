"""Headless tests for transcript layout and action metadata."""

from kaiyou.ui.transcript import render_md


def test_table_headers_stay_visible_before_first_row():
    raw = "| **Input file name** | Processed size |\n| --- | --- |"

    narrow = render_md(raw, width_chars=20)
    assert narrow == [
        ("Input file name · Processed size\n", ("body", "li0", "b"), None),
        ("\n", ("body", "gap"), None),
    ]

    wide = render_md(raw, width_chars=60)
    assert wide[:2] == [
        (" Input file name   Processed size\n", ("body", "table", "thead"), None),
        (" " + "─" * 32 + "\n", ("body", "table", "tline"), None),
    ]


def test_table_rows_keep_aligned_columns_and_narrow_cards():
    raw = "| Input file name | Processed size |\n| --- | --- |\n| melody.wav | 12 MB |"

    wide = render_md(raw, width_chars=60)
    assert wide[2] == (" melody.wav                 12 MB\n", ("body", "table"), None)

    narrow = render_md(raw, width_chars=20)
    assert narrow == [
        ("▸ melody.wav\n", ("body", "li0", "b"), None),
        ("Processed size: ", ("body", "li1", "dim"), None),
        ("12 MB\n", ("body", "li1"), None),
        ("\n", ("body", "gap"), None),
    ]


def test_markdown_preserves_command_copy_and_link_actions():
    raw = (
        "Use `/timer 10m`, [help](https://example.com/help), or https://example.com.\r\n"
        "```python\r\n"
        "  do_work()"
    )

    actions = [segment for segment in render_md(raw) if segment[2] is not None]
    assert actions == [
        ("/timer 10m", ("body", "p", "ic", "cmd"), ("cmd", "/timer 10m")),
        ("help", ("body", "p", "link"), ("url", "https://example.com/help")),
        ("https://example.com", ("body", "p", "link"), ("url", "https://example.com")),
        ("⧉ copy", ("body", "codehdr", "copy"), ("copy", "  do_work()")),
    ]
