from kaiyou.commands import _learn_options


def test_learn_options_preserve_quoted_windows_paths_and_flags():
    path, topic, deep, error = _learn_options(
        '"C:\\Users\\Joy Stick\\Research notes.txt" --deep --topic "AI systems"'
    )

    assert path == r"C:\Users\Joy Stick\Research notes.txt"
    assert topic == "AI systems"
    assert deep is True
    assert error is None


def test_learn_options_accept_flags_before_path():
    path, topic, deep, error = _learn_options(
        '--topic="storage design" --deep "D:\\Notes\\Library.md"'
    )

    assert path == r"D:\Notes\Library.md"
    assert topic == "storage design"
    assert deep is True
    assert error is None


def test_learn_options_reject_missing_topic_and_unknown_flags():
    assert _learn_options("--topic --deep file.md")[3] == "`--topic` needs a topic name."
    assert _learn_options("--unbounded file.md")[3].startswith("Unknown `/learn` option")
