"""Build study topics and recall cards from Markdown using only source text."""

import re


MAX_TOPICS = 512
MAX_LINE = 2_048
MAX_PARAGRAPH = 1_024
MAX_POINT = 350
MAX_LABEL = 120
MAX_POINTS = 5
MAX_CARDS = 3
MAX_TOPICS_DEEP = 1_024
MAX_LINE_DEEP = 4_096
MAX_PARAGRAPH_DEEP = 4_096
MAX_POINT_DEEP = 500
MAX_POINTS_DEEP = 12
MAX_CARDS_DEEP = 6

_HEADING = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.+?)\s*$")
_UNDERLINE = re.compile(r"^ {0,3}(=+|-+)[ \t]*$")
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
_LIST = re.compile(r"^ {0,3}(?:[-+*]|\d{1,9}[.)])[ \t]+(?:\[[ xX]\][ \t]+)?")
_QA = re.compile(r"^(Q|A):\s*(\S.*)$", re.I)
_SENTENCES = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9])")
_NUMBER = re.compile(r"(?<!\w)\d+(?:[.,]\d+)?(?:\s?(?:%|ms|Hz|kHz|BPM|dB|GB|MB))?(?!\w)", re.I)
_ACRONYM = re.compile(r"\b[A-Z][A-Z0-9]{1,11}\b")
_TERM = re.compile(r"\b[^\W\d_][\w-]{5,}\b")
_STOP = {"always", "another", "before", "because", "cannot", "different", "during", "example",
         "however", "instead", "should", "something", "through", "without"}


def _limited(text, size):
    return text if len(text) <= size else text[:size - 1].rstrip() + "…"


def _lines(text, max_line=MAX_LINE):
    """Yield bounded lines without constructing a copy of the document."""
    start = 0
    while start < len(text):
        newline = text.find("\n", start)
        end = len(text) if newline < 0 else newline
        yield text[start:min(end, start + max_line)].rstrip("\r")
        start = end + 1


def _prose(text):
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = text.replace("`", "").replace("**", "").replace("__", "")
    return " ".join(text.split())


def _cloze(point):
    # Prefer a measurement or acronym, then a distinctive word from the sentence.
    term = _NUMBER.search(point) or _ACRONYM.search(point)
    if term is None:
        term = max((match for match in _TERM.finditer(point) if match[0].casefold() not in _STOP),
                   key=lambda match: len(match[0]), default=None)
    if term is None or len(point.split()) < 4:
        return None
    return {"question": point[:term.start()] + "____" + point[term.end():],
            "answer": term[0], "evidence": point}


def topics(text, title, deep=False):
    """Return heading breadcrumbs, excerpt points, and source-backed recall cards."""
    max_topics = MAX_TOPICS_DEEP if deep else MAX_TOPICS
    max_line = MAX_LINE_DEEP if deep else MAX_LINE
    max_paragraph = MAX_PARAGRAPH_DEEP if deep else MAX_PARAGRAPH
    max_point = MAX_POINT_DEEP if deep else MAX_POINT
    max_points = MAX_POINTS_DEEP if deep else MAX_POINTS
    max_cards = MAX_CARDS_DEEP if deep else MAX_CARDS
    result, headings = [], []
    label = _limited(title.strip() or "Untitled", MAX_LABEL)
    points, cards, paragraph = [], [], ""
    question = None
    fence = None

    def add_points(content):
        if not content or len(points) >= max_points:
            return
        for sentence in _SENTENCES.split(_prose(content)):
            if len(points) == max_points:
                break
            point = _limited(sentence, max_point)
            if len(point.split()) >= 3 and point not in points:
                points.append(point)

    def finish_topic():
        add_points(paragraph)
        if not points and not cards:
            return
        for point in points:
            if len(cards) == max_cards:
                break
            card = _cloze(point)
            if card and all(card["answer"].casefold() != old["answer"].casefold() for old in cards):
                cards.append(card)
        result.append({"title": " > ".join(name for _, name in headings) or label,
                       "points": points, "cards": cards})

    for line in _lines(text, max_line):
        marker = _FENCE.match(line)
        if fence:
            if marker and marker[1].startswith(fence) and not marker[2].strip():
                fence = None
            continue
        if marker:
            add_points(paragraph)
            paragraph, question, fence = "", None, marker[1]
            continue
        stripped = line.strip()
        if line.startswith(("    ", "\t")) and stripped and not paragraph:
            question = None
            continue

        heading = _HEADING.match(line)
        underline = _UNDERLINE.fullmatch(line) if paragraph else None
        if heading or underline:
            if heading:
                depth, name = len(heading[1]), re.sub(r"[ \t]+#+$", "", heading[2])
            else:
                depth, name = (1 if underline[1].startswith("=") else 2), paragraph
                paragraph = ""
            finish_topic()
            if len(result) >= max_topics:
                return result
            name = re.sub(r"^/learn(?:\s+|$)", "", _prose(name), flags=re.I)
            while headings and headings[-1][0] >= depth:
                headings.pop()
            if name:
                headings.append((depth, _limited(name, MAX_LABEL)))
            points, cards, paragraph, question = [], [], "", None
            continue

        list_item = _LIST.match(line)
        if list_item:
            stripped = line[list_item.end():].strip()
        pair = _QA.fullmatch(stripped)
        if pair:
            add_points(paragraph)
            paragraph = ""
            content = _limited(_prose(pair[2]), MAX_POINT)
            if pair[1].upper() == "Q":
                question = content
            else:
                if question and content and len(cards) < max_cards:
                    cards.append({"question": question, "answer": content,
                                  "evidence": f"Q: {question}\nA: {content}"})
                question = None
        elif not stripped or list_item or stripped.startswith((">", "|", "/")):
            add_points(paragraph)
            paragraph = ""
            if stripped:
                question = None
                if list_item:
                    add_points(stripped)
        else:
            question = None
            if len(paragraph) < max_paragraph:
                paragraph = (paragraph + " " + stripped).strip()[:max_paragraph]

    finish_topic()
    return result
