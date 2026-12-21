"""Convert transcript Markdown to text, style tags, and click actions."""

import re

FENCE = re.compile(r"^\s*(```|~~~)\s*([\w+#.\-]*)\s*$")
TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")
INLINE = re.compile(
    r"(?P<code>`[^`\n]+`)"
    r"|(?P<bi>\*\*\*[^*\n]+?\*\*\*)"
    r"|(?P<b>\*\*[^*\n]+?\*\*|__[^_\n]+?__)"
    r"|(?P<s>~~[^~\n]+?~~)"
    r"|(?P<link>\[[^\]\n]+\]\((?:https?://|mailto:)[^)\s]+\))"
    r"|(?P<url>https?://[^\s<>()\[\]`]+[^\s<>()\[\]`.,;:!?'\"])"
    r"|(?P<i>(?<![\w*])\*(?!\s)[^*\n]+?\*(?![\w*])|(?<!\w)_(?!\s)[^_\n]+?_(?!\w))")
CMD_RE = re.compile(r"^/[a-z][\w-]*(\s.*)?$")


def md_inline(text: str, base: tuple = ()) -> list:
    """Inline markdown -> [(text, tags, extra)] where extra is None or (kind, value)."""
    out, pos = [], 0
    for m in INLINE.finditer(text):
        if m.start() > pos:
            out.append((text[pos:m.start()], base, None))
        k, s = m.lastgroup, m.group(0)
        if k == "code":
            inner = s[1:-1]
            if CMD_RE.match(inner):  # clicking a `/command` puts it in the input box (never auto-runs)
                out.append((inner, base + ("ic", "cmd"), ("cmd", inner)))
            else:
                out.append((inner, base + ("ic",), None))
        elif k == "bi":
            out.append((s[3:-3], base + ("bi",), None))
        elif k == "b":
            out.append((s[2:-2], base + ("b",), None))
        elif k == "s":
            out.append((s[2:-2], base + ("strike",), None))
        elif k == "i":
            out.append((s[1:-1], base + ("i",), None))
        elif k == "link":
            label, url = re.match(r"\[([^\]]+)\]\(([^)]+)\)", s).groups()
            out.append((label, base + ("link",), ("url", url)))
        elif k == "url":
            out.append((s, base + ("link",), ("url", s)))
        pos = m.end()
    if pos < len(text):
        out.append((text[pos:], base, None))
    return out


def _plain(s: str) -> str:
    s = re.sub(r"\*\*\*|\*\*|__|~~|`", "", s)
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
    return s.strip()


def _cells(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith("\\|"):
        s = s[:-1]
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", s)]


def render_md(raw: str, width_chars: int = 100, base: tuple = ("body",)) -> list:
    """Markdown -> list of (text, tags, extra). Works on partial (streaming) text."""
    out: list = []
    add = out.append
    lines = raw.replace("\r\n", "\n").split("\n")
    i, n, blank = 0, len(lines), False
    while i < n:
        ln = lines[i]
        fm = FENCE.match(ln)
        if fm:
            j, code = i + 1, []
            while j < n and not FENCE.match(lines[j]):
                code.append(lines[j])
                j += 1
            body = "\n".join(code)
            add((f" {fm.group(2) or 'code'}   ", base + ("codehdr",), None))
            add(("⧉ copy", base + ("codehdr", "copy"), ("copy", body)))
            add(("\n", base + ("codehdr",), None))
            for c in code or [""]:
                add((" " + c + "\n", base + ("code",), None))
            add(("\n", base + ("gap",), None))
            i, blank = j + 1, True
            continue
        if ln.lstrip().startswith("|") and i + 1 < n and TABLE_SEP.match(lines[i + 1]):
            rows = [_cells(ln)]
            j = i + 2
            while j < n and lines[j].lstrip().startswith("|"):
                rows.append(_cells(lines[j]))
                j += 1
            _render_table(rows, width_chars, base, add)
            i, blank = j, True
            continue
        if not ln.strip():
            if not blank and out:
                add(("\n", base + ("gap",), None))
            blank = True
            i += 1
            continue
        blank = False
        hm = re.match(r"^(#{1,6})\s+(.*)$", ln)
        if hm:
            tag = "h%d" % min(3, len(hm.group(1)))
            add((_plain(hm.group(2)) + "\n", base + (tag,), None))
            i += 1
            continue
        if re.match(r"^\s*([-*_])\s*(\1\s*){2,}$", ln):
            add(("─" * max(8, min(48, width_chars)) + "\n", base + ("hr",), None))
            i += 1
            continue
        lm = re.match(r"^(\s*)([-*+•]|\d{1,3}[.)])\s+(.*)$", ln)
        if lm:
            lvl = min(2, len(lm.group(1).replace("\t", "  ")) // 2)
            mk = lm.group(2)
            marker = ("•", "◦", "▪")[lvl] if not mk[0].isdigit() else mk
            tags = base + ("li%d" % lvl,)
            add((marker + " ", tags + ("limark",), None))
            out.extend(md_inline(lm.group(3), tags))
            add(("\n", tags, None))
            i += 1
            continue
        qm = re.match(r"^\s*>\s?(.*)$", ln)
        if qm:
            out.extend(md_inline(qm.group(1), base + ("quote",)))
            add(("\n", base + ("quote",), None))
            i += 1
            continue
        out.extend(md_inline(ln, base + ("p",)))
        add(("\n", base + ("p",), None))
        i += 1
    return out


_NUM_CELL = re.compile(r"[\d.,:%\s/]+\s*(B|KB|MB|GB|TB|ms|W|°C|MiB|s|%)?")


def _render_table(rows, width_chars, base, add):
    rows = [[_plain(c) for c in r] for r in rows]
    ncol = max(len(r) for r in rows)
    rows = [r + [""] * (ncol - len(r)) for r in rows]
    head, body = rows[0], rows[1:]
    has_head = any(h for h in head)
    src = rows if has_head else (body or rows)
    widths = [max(len(r[c]) for r in src) for c in range(ncol)]
    total = sum(widths) + 3 * (ncol - 1)
    if total <= width_chars:
        if has_head:
            add((" " + "   ".join(h.ljust(w) for h, w in zip(head, widths)).rstrip() + "\n", base + ("table", "thead"), None))
            add((" " + "─" * total + "\n", base + ("table", "tline"), None))
        for r in body:
            cells = [c.rjust(w) if c and _NUM_CELL.fullmatch(c) else c.ljust(w) for c, w in zip(r, widths)]
            add((" " + "   ".join(cells).rstrip() + "\n", base + ("table",), None))
    elif not body and has_head:
        # Keep the headings visible while the first row is still streaming.
        add((" · ".join(heading for heading in head if heading) + "\n", base + ("li0", "b"), None))
    else:  # too wide for the window: one small card per row
        for r in body:
            if has_head:
                add(("▸ " + (r[0] or "—") + "\n", base + ("li0", "b"), None))
                for h, c in zip(head[1:], r[1:]):
                    if c:
                        add((f"{h}: " if h else "", base + ("li1", "dim"), None))
                        add((c + "\n", base + ("li1",), None))
            else:
                first, rest = r[0], [x for x in r[1:] if x]
                add((first + (": " if rest else ""), base + ("li0", "b"), None))
                add((" · ".join(rest) + "\n", base + ("li0",), None))
    add(("\n", base + ("gap",), None))
