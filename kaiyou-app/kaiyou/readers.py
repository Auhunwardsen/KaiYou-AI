"""Plain text from documents: pdf, docx, pptx, xlsx, epub, odt and subtitle files (srt, vtt).

Files may come from the internet, so every archive is read with hard limits (member count, total unpacked bytes,
counted while reading) and XML with a DOCTYPE or ENTITY declaration is refused. Nothing is written to disk."""
import html as _html
import io
import logging
import os
import posixpath
import re
import sys
import zipfile
from urllib.parse import unquote
from xml.etree import ElementTree as ET

log = logging.getLogger("kaiyou.readers")

DOC_EXT = frozenset({".pdf", ".docx", ".pptx", ".xlsx", ".epub", ".odt", ".srt", ".vtt"})
MAX_MEMBERS = 10000
MAX_UNPACKED = 64 * 1024 * 1024
MAX_CHARS = 4_000_000
MAX_PDF_PAGES = 500
STAMP_EVERY = 60


class _Bad(Exception):
    pass


class _Zip:
    """A zip file read under limits. Sizes are counted from the bytes actually read, not from the zip header."""

    def __init__(self, path):
        self.z = zipfile.ZipFile(path)
        if len(self.z.infolist()) > MAX_MEMBERS:
            raise _Bad("too many members")
        self.left = MAX_UNPACKED

    def names(self):
        return self.z.namelist()

    def read(self, name):
        with self.z.open(name) as f:
            data = f.read(self.left + 1)
        if len(data) > self.left:
            raise _Bad("unpacked size limit")
        self.left -= len(data)
        return data

    def xml(self, name):
        return _safe_xml(self.read(name))

    def close(self):
        self.z.close()


def _safe_xml(data):
    low = data.lower().replace(b"\x00", b"")
    if b"<!doctype" in low or b"<!entity" in low:
        raise _Bad("DOCTYPE or ENTITY in xml")
    return ET.fromstring(data)


def _local(tag):
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _num_key(name):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", name)]


def _join(parts):
    return "\n".join(p for p in parts if p).strip()[:MAX_CHARS]


def html_text(html):
    """(title, readable text) from HTML."""
    from .powertools import html_to_text
    return html_to_text(html)


# ---------------------------------------------------------------- subtitles
_CUE = re.compile(r"^\s*(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{1,3})\s*-->")
_TAG = re.compile(r"<[^>]*>")


def _stamp(sec):
    h, rest = divmod(int(sec), 3600)
    m, s = divmod(rest, 60)
    return f"[{h}:{m:02d}:{s:02d}]" if h else f"[{m}:{s:02d}]"


def subtitle_text(raw):
    """SRT or VTT as readable paragraphs with a time marker about every minute."""
    paras, cur, last_mark, prev = [], [], None, set()
    for block in re.split(r"\n\s*\n", raw.replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff")):
        lines = block.split("\n")
        idx = next((i for i, ln in enumerate(lines) if _CUE.match(ln)), None)
        if idx is None:
            continue  # WEBVTT header, NOTE, STYLE, REGION or junk
        m = _CUE.match(lines[idx])
        start = int(m.group(1) or 0) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
        texts = []
        for ln in lines[idx + 1:]:
            ln = _html.unescape(_TAG.sub("", ln)).strip()
            if ln:
                texts.append(ln)
        fresh = [t for t in texts if t not in prev]  # automatic captions repeat the previous line in the next cue
        prev = set(texts)
        if not fresh:
            continue
        if last_mark is None or start - last_mark >= STAMP_EVERY:
            if cur:
                paras.append(" ".join(cur))
            cur, last_mark = [_stamp(start)], start
        cur.extend(fresh)
    if cur:
        paras.append(" ".join(cur))
    return "\n\n".join(paras)[:MAX_CHARS]


# ---------------------------------------------------------------- office formats
def _read_pdf(path):
    try:
        from pypdf import PdfReader
    except ImportError:
        from .media_text import tools_dir
        if not os.path.isdir(os.path.join(tools_dir(), "pypdf")):
            return ""
        sys.path.append(tools_dir())  # last, so it only fills in what is missing
        from pypdf import PdfReader
    reader = PdfReader(path)
    if reader.is_encrypted and not reader.decrypt(""):
        return ""
    return _join((p.extract_text() or "") for p in reader.pages[:MAX_PDF_PAGES])


def _read_docx(path):
    z = _Zip(path)
    try:
        root = z.xml("word/document.xml")
    finally:
        z.close()
    return _join("".join(t.text or "" for t in p.iter() if _local(t.tag) == "t") for p in root.iter()
                 if _local(p.tag) == "p")


def _read_pptx(path):
    z = _Zip(path)
    try:
        slides = sorted((n for n in z.names() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)), key=_num_key)
        out = []
        for n in slides:
            root = z.xml(n)
            out.append(_join("".join(t.text or "" for t in p.iter() if _local(t.tag) == "t")
                             for p in root.iter() if _local(p.tag) == "p"))
        return _join(out)
    finally:
        z.close()


def _read_xlsx(path):
    z = _Zip(path)
    try:
        names = z.names()
        shared = []
        if "xl/sharedStrings.xml" in names:
            for si in z.xml("xl/sharedStrings.xml"):
                shared.append("".join(t.text or "" for t in si.iter() if _local(t.tag) == "t"))
        out, size = [], 0
        for n in sorted((n for n in names if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)), key=_num_key):
            for row in z.xml(n).iter():
                if _local(row.tag) != "row":
                    continue
                cells = []
                for c in row:
                    kind, val = c.get("t"), ""
                    if kind == "inlineStr":
                        val = "".join(t.text or "" for t in c.iter() if _local(t.tag) == "t")
                    else:
                        v = next((x.text for x in c if _local(x.tag) == "v"), None) or ""
                        if kind == "s" and v.isdigit():
                            v = shared[int(v)] if int(v) < len(shared) else ""
                        val = v
                    cells.append(val.replace("\t", " ").replace("\n", " "))
                line = "\t".join(cells).rstrip("\t")
                if line:
                    out.append(line)
                    size += len(line)
                if size > MAX_CHARS:
                    return _join(out)
        return _join(out)
    finally:
        z.close()


def _odf_text(el, out):
    for node in el:
        name = _local(node.tag)
        if name == "tab":
            out.append("\t")
        elif name == "line-break":
            out.append("\n")
        elif name == "s":
            out.append(" " * min(100, int(node.get("{urn:oasis:names:tc:opendocument:xmlns:text:1.0}c") or 1)))
        else:
            if node.text:
                out.append(node.text)
            _odf_text(node, out)
        if node.tail:
            out.append(node.tail)


def _read_odt(path):
    z = _Zip(path)
    try:
        root = z.xml("content.xml")
    finally:
        z.close()
    paras = []
    for el in root.iter():
        if _local(el.tag) in ("p", "h"):
            out = [el.text or ""]
            _odf_text(el, out)
            paras.append("".join(out))
    return _join(paras)


def _read_epub(path):
    z = _Zip(path)
    try:
        names = set(z.names())
        order = []
        try:
            rootfile = next(e.get("full-path") for e in z.xml("META-INF/container.xml").iter()
                            if _local(e.tag) == "rootfile")
            opf = z.xml(rootfile)
            base = posixpath.dirname(rootfile)
            manifest = {e.get("id"): e.get("href") for e in opf.iter() if _local(e.tag) == "item"}
            for e in opf.iter():
                if _local(e.tag) == "itemref" and manifest.get(e.get("idref")):
                    order.append(posixpath.normpath(posixpath.join(base, unquote(manifest[e.get("idref")]))))
        except (KeyError, StopIteration, ET.ParseError, _Bad):
            order = []
        if not order:
            order = sorted(n for n in names if n.lower().endswith((".xhtml", ".html", ".htm")))
        out, size = [], 0
        for n in order:
            if n not in names:
                continue
            text = html_text(z.read(n).decode("utf-8", "replace"))[1]
            if text:
                out.append(text)
                size += len(text)
            if size > MAX_CHARS:
                break
        return _join(out)
    finally:
        z.close()


_READERS = {".pdf": _read_pdf, ".docx": _read_docx, ".pptx": _read_pptx, ".xlsx": _read_xlsx,
            ".odt": _read_odt, ".epub": _read_epub}


def read_document(path):
    """Plain text of a document, or '' when it is unreadable, corrupt, encrypted or too large. Never raises."""
    ext = os.path.splitext(str(path))[1].lower()
    try:
        if ext in (".srt", ".vtt"):
            with open(path, "rb") as f:
                raw = f.read(16 * 1024 * 1024)
            return subtitle_text(raw.decode("utf-8", "replace"))
        fn = _READERS.get(ext)
        return fn(path) if fn else ""
    except Exception as e:  # corrupt, encrypted, truncated, over the limits, permission denied ...
        log.info("could not read %s: %s", path, e)
        return ""
