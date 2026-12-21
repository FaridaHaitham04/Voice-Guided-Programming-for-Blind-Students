import json
from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi.responses import StreamingResponse

from app.action_router import AppLessonSummary, AppStateContext, match_fast_path
from app.code_dictation import (
    DictateCodeRequest,
    code_line_to_spoken_syntax,
    deterministic_spoken_to_python,
)
from app.main import (
    PracticeIntroduceRequest,
    _build_practice_intro_fallback,
    _ndjson_tutor_stream,
    app,
    dictate_editor_line,
    introduce_practice,
)


def _sample_state() -> AppStateContext:
    return AppStateContext(
        view="workspace",
        active_lesson_id="for-loop",
        active_lesson_title="For Loop (with range)",
        lesson_tab="practice",
        active_file="for_loop.py",
        cursor_line=1,
        audio_playing=False,
        available_lessons=[
            AppLessonSummary(id="getting-started", title="Welcome to BlindCode", file="getting_started.py"),
            AppLessonSummary(id="for-loop", title="For Loop (with range)", file="for_loop.py"),
            AppLessonSummary(id="while-loop", title="While Loop", file="while_loop.py"),
        ],
    )


def test_lessons_json_parity_and_two_way_examples():
    root = Path(__file__).resolve().parents[2]
    fe_path = root / "src" / "data" / "lessonsData.json"
    be_path = root / "backend" / "app" / "lessons_data.json"

    fe_data = json.loads(fe_path.read_text(encoding="utf-8"))
    be_data = json.loads(be_path.read_text(encoding="utf-8"))
    assert fe_data == be_data

    coding_lessons = [l for l in fe_data if l["id"] != "getting-started"]
    assert len(coding_lessons) == 6
    for lesson in coding_lessons:
        assert lesson["starter_code"] == ""
        assert lesson["default_output"] == []
        assert isinstance(lesson["practice_expected_output"], list)
        assert len(lesson["practice_expected_output"]) > 0
        ex = lesson["example"]
        code_lines = ex["code"].splitlines()
        assert 1 <= len(code_lines) <= 5
        assert ex["behavior_explanation"].strip()
        assert len(ex["syntax_lines"]) == len(code_lines)
        assert ex["syntax_reading"].strip()


def test_no_duplicate_assistant_route():
    matches = [
        r for r in app.routes if getattr(r, "path", None) == "/api/assistant/route"
    ]
    assert len(matches) == 1


def test_deterministic_spoken_to_python_patterns():
    cases = [
        (
            "four number in range open parenthesis one comma six close parenthesis colon",
            "for number in range(1, 6):",
            0,
        ),
        (
            "indent four spaces print open parenthesis number close parenthesis",
            "    print(number)",
            4,
        ),
        (
            "fruits equals open square bracket double quote apple double quote comma double quote banana double quote close square bracket",
            'fruits = ["apple", "banana"]',
            0,
        ),
        (
            "while count greater than zero colon",
            "while count > 0:",
            0,
        ),
        (
            "indent eight spaces continue",
            "        continue",
            8,
        ),
        (
            "indent four spaces if n equals equals three colon",
            "    if n == 3:",
            4,
        ),
        (
            "name equals double quote Ada double quote",
            'name = "Ada"',
            0,
        ),
        (
            "indent four spaces count equals count minus one",
            "    count = count - 1",
            4,
        ),
    ]
    for utterance, expected_code, expected_indent in cases:
        code_line, indent_spaces, is_valid = deterministic_spoken_to_python(utterance)
        assert code_line == expected_code, f"Failed for {utterance!r}: got {code_line!r}"
        assert indent_spaces == expected_indent
        assert is_valid is True


def test_code_line_to_spoken_syntax():
    spoken_for = code_line_to_spoken_syntax("for number in range(1, 6):")
    assert "for, number, in, range, open parenthesis, 1, comma, 6, close parenthesis, colon" == spoken_for

    spoken_indented = code_line_to_spoken_syntax("    print(number)")
    assert "indent 4 spaces, print, open parenthesis, number, close parenthesis" == spoken_indented

    spoken_str = code_line_to_spoken_syntax('name = "Ada"')
    assert "name, equals, double quote, Ada, double quote" == spoken_str


def test_dictate_editor_line_deterministic_and_indent_warning():
    res = dictate_editor_line(
        DictateCodeRequest(
            utterance="print open parenthesis number close parenthesis",
            existing_code="for number in range(1, 6):",
        )
    )
    assert res.source == "deterministic"
    assert res.code_line == "print(number)"
    assert res.warning is not None
    assert "four spaces" in res.warning.lower()


def test_dictate_editor_line_llm_fallback():
    mock_resp = MagicMock()
    mock_resp.message.content = json.dumps(
        {
            "code_line": "for n in range(1, 6):",
            "indent_spaces": 0,
            "warning": "",
        }
    )
    with patch("app.main.get_ollama_client") as mock_get_client:
        mock_ollama = MagicMock()
        mock_ollama.chat.return_value = mock_resp
        mock_get_client.return_value = mock_ollama

        res = dictate_editor_line(
            DictateCodeRequest(utterance="for n in range 1 6 missing syntax")
        )
        assert res.source == "llm"
        assert res.code_line == "for n in range(1, 6):"
        assert "colon" in res.spoken_syntax


def test_practice_introduce_streaming_and_offline_fallback():
    fake_chunks = [
        {"message": {"content": "Welcome to practice. "}},
        {"message": {"content": "Your editor is empty. Start dictating line 1."}},
    ]
    with patch("app.main.get_ollama_client") as mock_get_client:
        mock_ollama = MagicMock()
        mock_ollama.chat.return_value = iter(fake_chunks)
        mock_get_client.return_value = mock_ollama

        resp = introduce_practice(PracticeIntroduceRequest(lesson_id="for-loop"))
        assert isinstance(resp, StreamingResponse)
        assert resp.media_type == "application/x-ndjson"
        call_kwargs = mock_ollama.chat.call_args.kwargs
        assert call_kwargs["model"] == "qwen2.5-coder:1.5b"
        assert call_kwargs["stream"] is True

    events = [
        json.loads(line)
        for line in _ndjson_tutor_stream(iter(fake_chunks), "qwen2.5-coder:1.5b")
    ]
    sentences = [e["text"] for e in events if e["type"] == "sentence"]
    assert "Welcome to practice." in sentences
    assert any("empty" in s.lower() for s in sentences)

    fallback_sentences = _build_practice_intro_fallback(
        "While Loop",
        "Write a while loop countdown from 3 to 1.",
        ["Check a condition before each repetition."],
    )
    joined_fallback = " ".join(fallback_sentences).lower()
    assert "while loop" in joined_fallback
    assert "countdown from 3 to 1" in joined_fallback
    assert "check a condition" in joined_fallback
    assert "empty" in joined_fallback
    assert "dictat" in joined_fallback

    with patch("app.main.get_ollama_client") as mock_get_client:
        mock_ollama = MagicMock()
        mock_ollama.chat.side_effect = ConnectionError("Ollama offline")
        mock_get_client.return_value = mock_ollama

        resp = introduce_practice(PracticeIntroduceRequest(lesson_id="while-loop"))
        assert isinstance(resp, StreamingResponse)
        assert resp.media_type == "application/x-ndjson"


def test_action_router_new_fast_paths():
    state = _sample_state()

    assert match_fast_path("explain the example", state).actions[0].type == "example.explain"
    assert match_fast_path("what does the example do", state).actions[0].type == "example.explain"
    assert match_fast_path("read example syntax", state).actions[0].type == "example.read_syntax"
    assert match_fast_path("read the example", state).actions[0].type == "example.read_both"
    assert match_fast_path("read practice task", state).actions[0].type == "practice.read"
    assert match_fast_path("start dictating", state).actions[0].type == "editor.start_dictation"
    assert match_fast_path("stop dictating", state).actions[0].type == "editor.stop_dictation"

    dictate = match_fast_path("dictate for n in range open parenthesis 1 comma 6 close parenthesis colon", state)
    assert dictate.actions[0].type == "editor.dictate_line"
    assert "for n in range" in dictate.actions[0].params["utterance"]

    replace = match_fast_path("replace line 2 with print open parenthesis n close parenthesis", state)
    assert replace.actions[0].type == "editor.replace_line"
    assert replace.actions[0].params["line"] == 2

    delete_last = match_fast_path("delete last line", state)
    assert delete_last.actions[0].type == "editor.delete_line"
    assert delete_last.actions[0].params["line"] is None

    delete_num = match_fast_path("delete line 3", state)
    assert delete_num.actions[0].type == "editor.delete_line"
    assert delete_num.actions[0].params["line"] == 3

    assert match_fast_path("clear editor", state).actions[0].type == "editor.clear"
    assert match_fast_path("check my code", state).actions[0].type == "code.check"
