import json
from unittest.mock import MagicMock, patch

from app.action_router import (
    AppLessonSummary,
    AppStateContext,
    AssistantRouteRequest,
    match_fast_path,
    strip_wake_phrase,
)
from app.main import route_assistant_command


def _sample_state(view: str = "workspace") -> AppStateContext:
    return AppStateContext(
        view=view,
        active_lesson_id="for-loop",
        active_lesson_title="For Loop (with range)",
        lesson_tab="script",
        active_file="for_loop.py",
        cursor_line=3,
        audio_playing=True,
        available_lessons=[
            AppLessonSummary(id="getting-started", title="Welcome to BlindCode", file="getting_started.py"),
            AppLessonSummary(id="for-loop", title="For Loop (with range)", file="for_loop.py"),
            AppLessonSummary(id="while-loop", title="While Loop", file="while_loop.py"),
            AppLessonSummary(id="loop-control", title="Loop Control: break & continue", file="loop_control.py"),
            AppLessonSummary(id="variables", title="Variables in Python", file="variables.py"),
        ],
    )


def test_strip_wake_phrase_variants():
    assert strip_wake_phrase("Hey, Vision, stop the recording") == "stop the recording"
    assert strip_wake_phrase("hey mission pause the lesson") == "pause the lesson"
    assert strip_wake_phrase("Okay Vision: go to practice") == "go to practice"
    assert strip_wake_phrase("Hey Vision") == ""


def test_fast_path_audio_and_silence_commands():
    state = _sample_state()

    res_pause = match_fast_path("Hey Vision, pause the recording", state)
    assert res_pause is not None
    assert res_pause.source == "fast-path"
    assert res_pause.actions[0].type == "audio.pause"

    res_stop = match_fast_path("stop the lesson record", state)
    assert res_stop is not None
    assert res_stop.actions[0].type == "audio.stop"

    res_replay = match_fast_path("replay the lesson record", state)
    assert res_replay is not None
    assert res_replay.actions[0].type == "audio.replay"

    res_seek = match_fast_path("rewind 15 seconds", state)
    assert res_seek is not None
    assert res_seek.actions[0].type == "audio.seek_relative"
    assert res_seek.actions[0].params["seconds"] == -15

    res_silence = match_fast_path("Hey Vision, stop", state)
    assert res_silence is not None
    assert [a.type for a in res_silence.actions] == ["audio.stop", "tutor.stop"]


def test_fast_path_navigation_tabs_and_code_commands():
    state = _sample_state()

    assert match_fast_path("move to the next lesson", state).actions[0].type == "lesson.next"
    assert match_fast_path("go to practice", state).actions[0].type == "tab.practice"
    assert match_fast_path("show the lesson script", state).actions[0].type == "tab.script"
    assert match_fast_path("run my code", state).actions[0].type == "code.run"
    assert match_fast_path("read the output", state).actions[0].type == "code.read_output"
    assert match_fast_path("where am i", state).actions[0].type == "lesson.where_am_i"
    assert match_fast_path("what can you do", state).actions[0].type == "app.help"
    assert match_fast_path("sign out", state).actions[0].type == "auth.signout"

    open_while = match_fast_path("open the while loop lesson", state)
    assert open_while is not None
    assert open_while.actions[0].type == "lesson.open"
    assert open_while.actions[0].params["lesson_id"] == "while-loop"

    read_line = match_fast_path("read line 3", state)
    assert read_line is not None
    assert read_line.actions[0].type == "code.read_line"
    assert read_line.actions[0].params["line"] == 3


def test_fast_path_routes_conceptual_questions_to_tutor_ask():
    state = _sample_state()
    res = match_fast_path("Hey Vision, what is a while loop in Python?", state)
    assert res is not None
    assert res.actions[0].type == "tutor.ask"
    assert "while loop" in res.actions[0].params["question"].lower()


def test_compound_command_uses_llm_structured_output():
    mock_resp = MagicMock()
    mock_resp.message.content = json.dumps(
        {
            "actions": [
                {"type": "audio.stop", "params": {}},
                {"type": "lesson.open", "params": {"lesson_id": "while-loop"}},
                {"type": "tab.practice", "params": {}},
            ],
            "spoken_response": "Stopped the recording and opened while loop practice.",
        }
    )

    with patch("app.main.get_ollama_client") as mock_get_client:
        mock_ollama = MagicMock()
        mock_ollama.chat.return_value = mock_resp
        mock_get_client.return_value = mock_ollama

        req = AssistantRouteRequest(
            utterance="Hey Vision, stop this recording and open the while loop practice",
            app_state=_sample_state(),
        )
        res = route_assistant_command(req)

        assert res.source == "llm"
        assert [a.type for a in res.actions] == ["audio.stop", "lesson.open", "tab.practice"]
        assert res.actions[1].params["lesson_id"] == "while-loop"
        assert "while loop" in res.spoken_response.lower()


def test_llm_malformed_json_or_offline_falls_back_to_tutor_ask():
    with patch("app.main.get_ollama_client") as mock_get_client:
        mock_ollama = MagicMock()
        mock_ollama.chat.side_effect = ConnectionError("Ollama offline")
        mock_get_client.return_value = mock_ollama

        req = AssistantRouteRequest(
            utterance="Hey Vision, check my loop and tell me if it counts right",
            app_state=_sample_state(),
        )
        res = route_assistant_command(req)

        assert res.source == "fallback"
        assert len(res.actions) == 1
        assert res.actions[0].type == "tutor.ask"
