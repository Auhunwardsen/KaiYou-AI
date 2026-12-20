from kaiyou.study_outline import MAX_CARDS, MAX_POINTS, MAX_TOPICS, topics


def test_nested_and_custom_headings_keep_full_breadcrumb():
    text = """# Compression
Compression reduces the difference between quiet and loud sounds.

## /learn Attack
- A 10 ms attack helps preserve the initial transient.
- Fast attack times bring peaks under control.

### Envelope
The attack stage starts the gain reduction envelope.

## Release
Release governs how quickly gain returns to normal.
"""
    outline = topics(text, "Audio notes")
    assert [topic["title"] for topic in outline] == [
        "Compression", "Compression > Attack", "Compression > Attack > Envelope", "Compression > Release"
    ]
    attack = outline[1]
    assert attack["points"][0] == "A 10 ms attack helps preserve the initial transient."
    assert attack["cards"][0] == {
        "question": "A ____ attack helps preserve the initial transient.",
        "answer": "10 ms",
        "evidence": attack["points"][0],
    }


def test_authored_questions_take_priority_and_code_has_no_effect():
    text = """The default attack is 10 ms.

Q: What does a slower attack preserve?
A: The initial transient.

```python
## Nonstudy
Q: What shouldn't be parsed?
A: This code block.
```

    Q: What else should be skipped?
    A: Indented code.
"""
    [topic] = topics(text, "Compression notes")
    assert topic["title"] == "Compression notes"
    assert topic["cards"][0] == {
        "question": "What does a slower attack preserve?",
        "answer": "The initial transient.",
        "evidence": "Q: What does a slower attack preserve?\nA: The initial transient.",
    }
    assert [card["answer"] for card in topic["cards"]] == ["The initial transient.", "10 ms"]
    assert len(topic["points"]) == 1


def test_wrapped_prose_and_setext_headings():
    text = ("Setup\n=====\n\nLevel controls\n--------------\n\n"
            "The interface preserves\nheadroom while recording. Keep peak levels below clipping.")
    [topic] = topics(text, "Recording")
    assert topic["title"] == "Setup > Level controls"
    assert topic["points"] == [
        "The interface preserves headroom while recording.",
        "Keep peak levels below clipping.",
    ]


def test_large_inputs_have_bounded_output_and_keep_later_headings():
    body = "\n".join(f"- Record mic {i} through the tracking input." for i in range(12))
    text = "x" * 1_000_000 + f"\n# First\n{body}\n"
    text += "".join(f"\n# Topic {i}\nRecord percussion through a different input.\n" for i in range(MAX_TOPICS))
    outline = topics(text, "Large notes")
    assert outline[0]["title"] == "First"
    assert len(outline) == MAX_TOPICS
    assert len(outline[0]["points"]) == MAX_POINTS
    assert len(outline[0]["cards"]) == MAX_CARDS


def test_deep_mode_expands_source_backed_points_and_checks():
    text = "# Oscillator\n" + "\n".join(
        f"- At {i} kHz, the oscillator carries harmonic energy through the filter."
        for i in range(1, 13)
    )

    [standard] = topics(text, "Audio notes")
    [deep] = topics(text, "Audio notes", deep=True)

    assert len(standard["points"]) == MAX_POINTS
    assert len(standard["cards"]) == MAX_CARDS
    assert len(deep["points"]) == 12
    assert len(deep["cards"]) == 6
