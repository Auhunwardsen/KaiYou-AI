import time
import zipfile
from unittest.mock import Mock

import pytest

from kaiyou import readers
from kaiyou.service import KaiYouService

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
S = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
T = "urn:oasis:names:tc:opendocument:xmlns:text:1.0"


def make_zip(path, files):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)
    return path


def make_epub(path, extra=None):
    files = {
        "mimetype": "application/epub+zip",
        "META-INF/container.xml": '<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles>'
                                  '<rootfile full-path="OEBPS/content.opf"/></rootfiles></container>',
        "OEBPS/content.opf": '<package xmlns="http://www.idpf.org/2007/opf"><manifest>'
                             '<item id="a" href="a.xhtml"/><item id="b" href="b.xhtml"/></manifest>'
                             '<spine><itemref idref="b"/><itemref idref="a"/></spine></package>',
        "OEBPS/a.xhtml": '<?xml version="1.0"?><!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.1//EN" "x.dtd">'
                         '<html><head><title>A</title></head><body><p>second chapter zinnia</p></body></html>',
        "OEBPS/b.xhtml": '<html><body><p>first chapter begonia</p></body></html>',
    }
    files.update(extra or {})
    return make_zip(path, files)


def test_doc_ext():
    assert readers.DOC_EXT == {".pdf", ".docx", ".pptx", ".xlsx", ".epub", ".odt", ".srt", ".vtt"}


def test_docx_pptx_odt(tmp_path):
    docx = make_zip(tmp_path / "a.docx", {"word/document.xml":
                    f'<w:document xmlns:w="{W}"><w:body><w:p><w:r><w:t>Hello</w:t></w:r><w:r><w:t> docx</w:t></w:r>'
                    f'</w:p><w:p><w:r><w:t>Line two</w:t></w:r></w:p></w:body></w:document>'})
    text = readers.read_document(docx)
    assert "Hello docx" in text and "Line two" in text
    slides = {f"ppt/slides/slide{i}.xml": f'<p:sld xmlns:p="x" xmlns:a="{A}"><a:p><a:r><a:t>slide {i} text</a:t></a:r>'
              f'</a:p></p:sld>' for i in (1, 2, 10)}
    text = readers.read_document(make_zip(tmp_path / "a.pptx", slides))
    assert text.index("slide 2 text") < text.index("slide 10 text")
    odt = make_zip(tmp_path / "a.odt", {"content.xml":
                   f'<office:document-content xmlns:office="o" xmlns:text="{T}"><office:body><office:text>'
                   f'<text:h>Title</text:h><text:p>one<text:s text:c="2"/>two<text:tab/>x<text:span>span</text:span>'
                   f'</text:p></office:text></office:body></office:document-content>'})
    text = readers.read_document(odt)
    assert "Title" in text and "one  two\txspan" in text


def test_xlsx(tmp_path):
    sheet1 = (f'<worksheet xmlns="{S}"><sheetData><row><c t="s"><v>0</v></c><c t="inlineStr"><is><t>inline</t></is>'
              f'</c><c><v>42</v></c></row><row><c t="s"><v>1</v></c></row></sheetData></worksheet>')
    sheet2 = f'<worksheet xmlns="{S}"><sheetData><row><c t="s"><v>2</v></c></row></sheetData></worksheet>'
    sst = f'<sst xmlns="{S}"><si><t>alpha</t></si><si><r><t>be</t></r><r><t>ta</t></r></si><si><t>gamma</t></si></sst>'
    path = make_zip(tmp_path / "a.xlsx", {"xl/sharedStrings.xml": sst, "xl/worksheets/sheet1.xml": sheet1,
                                          "xl/worksheets/sheet2.xml": sheet2})
    assert readers.read_document(path) == "alpha\tinline\t42\nbeta\ngamma"


def test_epub_spine_order_and_doctype(tmp_path):
    text = readers.read_document(make_epub(tmp_path / "a.epub"))
    assert text.index("begonia") < text.index("zinnia")


def test_html_text():
    title, text = readers.html_text("<html><head><title>Hi</title></head><body><p>body words</p></body></html>")
    assert title == "Hi" and "body words" in text


def test_zip_bomb_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(readers, "MAX_UNPACKED", 100_000)
    big = f'<w:document xmlns:w="{W}"><w:body><w:p><w:r><w:t>{"a" * 200_000}</w:t></w:r></w:p></w:body></w:document>'
    path = make_zip(tmp_path / "bomb.docx", {"word/document.xml": big})
    assert path.stat().st_size < 5000
    assert readers.read_document(path) == ""
    monkeypatch.setattr(readers, "MAX_MEMBERS", 3)
    many = make_zip(tmp_path / "many.pptx", {f"f{i}.txt": "x" for i in range(10)})
    assert readers.read_document(many) == ""


def test_entity_bomb_is_refused(tmp_path):
    bomb = ('<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;">]>'
            f'<w:document xmlns:w="{W}"><w:body><w:p><w:r><w:t>&b;</w:t></w:r></w:p></w:body></w:document>')
    assert readers.read_document(make_zip(tmp_path / "e.docx", {"word/document.xml": bomb})) == ""
    # a hostile DOCTYPE inside the OPF is refused too, so the epub falls back to the html files it holds
    evil = make_epub(tmp_path / "e.epub", {"OEBPS/content.opf": '<!DOCTYPE x [<!ENTITY a "b">]><package/>'})
    assert "zinnia" in readers.read_document(evil)


def test_corrupt_missing_and_wrong_files(tmp_path):
    for name in ("bad.docx", "bad.pptx", "bad.xlsx", "bad.epub", "bad.odt", "bad.pdf"):
        p = tmp_path / name
        p.write_bytes(b"PK\x03\x04 this is not really a file")
        assert readers.read_document(p) == ""
    truncated = make_epub(tmp_path / "t.epub")
    truncated.write_bytes(truncated.read_bytes()[:-60])
    assert isinstance(readers.read_document(truncated), str)
    assert readers.read_document(tmp_path / "missing.xlsx") == ""
    assert readers.read_document(tmp_path / "x.unknown") == ""


def test_pdf_missing_library_or_bad_file(tmp_path, monkeypatch):
    p = tmp_path / "a.pdf"
    p.write_bytes(b"%PDF-1.4\n garbage")
    assert readers.read_document(p) == ""
    monkeypatch.setitem(__import__("sys").modules, "pypdf", None)  # import fails: library absent
    assert readers.read_document(p) == ""


def test_pdf_real_text(tmp_path):
    pypdf = pytest.importorskip("pypdf")
    from pypdf import PdfWriter
    w = PdfWriter()
    w.add_blank_page(200, 200)
    p = tmp_path / "blank.pdf"
    with open(p, "wb") as f:
        w.write(f)
    assert isinstance(readers.read_document(p), str) and pypdf


def test_pdf_encrypted(tmp_path):
    pytest.importorskip("pypdf")
    from pypdf import PdfWriter
    w = PdfWriter()
    w.add_blank_page(200, 200)
    try:
        w.encrypt("secret")
    except Exception:
        pytest.skip("no encryption backend")
    p = tmp_path / "enc.pdf"
    with open(p, "wb") as f:
        w.write(f)
    assert readers.read_document(p) == ""


def test_rolling_captions():
    vtt = ("WEBVTT\nKind: captions\nLanguage: en\n\nSTYLE\n::cue { color: red }\n\nNOTE a comment\n\n"
           "00:00:00.000 --> 00:00:02.000 align:start position:0%\nhello<00:00:00.500><c> there</c>\n\n"
           "00:00:02.000 --> 00:00:02.010\nhello there\n\n"
           "00:00:02.010 --> 00:00:04.000\nhello there\nthis is a test\n\n"
           "00:00:04.000 --> 00:00:04.010\nthis is a test\n\n"
           "00:00:04.010 --> 00:00:06.000\nthis is a test\nof captions\n\n"
           "00:01:05.000 --> 00:01:07.000\nlater &amp; louder\n\n"
           "01:02:03.000 --> 01:02:05.000\nan hour in\n")
    out = readers.subtitle_text(vtt)
    assert out == "[0:00] hello there this is a test of captions\n\n[1:05] later & louder\n\n[1:02:03] an hour in"


def test_srt_numbers_dropped(tmp_path):
    srt = "1\r\n00:00:01,000 --> 00:00:02,000\r\n<i>First</i> line\r\n\r\n2\r\n00:00:30,000 --> 00:00:31,000\r\nSecond\r\n"
    p = tmp_path / "a.srt"
    p.write_bytes(srt.encode("utf-8"))
    assert readers.read_document(p) == "[0:01] First line Second"


def test_text_is_capped(tmp_path, monkeypatch):
    monkeypatch.setattr(readers, "MAX_CHARS", 50)
    sst = f'<sst xmlns="{S}">' + "".join(f"<si><t>{'w' * 30}</t></si>" for _ in range(5)) + "</sst>"
    rows = "".join(f'<row><c t="s"><v>{i}</v></c></row>' for i in range(5))
    p = make_zip(tmp_path / "c.xlsx", {"xl/sharedStrings.xml": sst, "xl/worksheets/sheet1.xml":
                                       f'<worksheet xmlns="{S}"><sheetData>{rows}</sheetData></worksheet>'})
    assert len(readers.read_document(p)) <= 50


def test_folder_with_epub_is_learned(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path / "profile"))
    monkeypatch.setattr("kaiyou.service.setup_logging", lambda: None)
    svc = KaiYouService(start_workers=False)
    svc.brain.embed_query = Mock(return_value=None)
    folder = tmp_path / "library"
    folder.mkdir()
    make_epub(folder / "book.epub")
    try:
        ok, _ = svc.brain.learn(str(folder))
        assert ok
        deadline = time.time() + 20
        while time.time() < deadline and (svc.brain.job or {}).get("state") == "running":
            time.sleep(0.05)
        assert svc.brain.job["state"] == "done", svc.brain.job
        assert svc.store.keyword_search_chunks("begonia")
    finally:
        svc.shutdown()
