"""
action_router.py – Hybrid voice command router for BlindCode ("Hey, Vision").

Combines:
  1. Tier 1 deterministic fast-path (<10ms) for instant reflex voice commands
     (stop, pause, replay, next lesson, go to practice, run code, etc.).
  2. Tier 2 Ollama structured JSON router using qwen2.5-coder:1.5b for natural
     phrasing and multi-step compound commands, with safe fallback to `tutor.ask`.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Callable, Literal, get_args

from pydantic import BaseModel, Field

from app.lessons_data import get_all_lessons
from app.tutor_context import clean_for_speech

ActionName = Literal[
    "audio.play",
    "audio.pause",
    "audio.stop",
    "audio.replay",
    "audio.seek_relative",
    "audio.set_speed",
    "audio.mute",
    "audio.unmute",
    "lesson.next",
    "lesson.previous",
    "lesson.open",
    "lesson.list",
    "lesson.where_am_i",
    "tab.practice",
    "tab.script",
    "file.open",
    "editor.focus",
    "code.run",
    "code.read_output",
    "code.read_line",
    "code.read_all",
    "code.reset",
    "code.save",
    "tutor.stop",
    "tutor.repeat",
    "tutor.set_speed",
    "tutor.teach",
    "tutor.ask",
    "tutor.new_example",
    "example.explain",
    "example.read_syntax",
    "example.read_both",
    "practice.read",
    "editor.start_dictation",
    "editor.stop_dictation",
    "editor.dictate_line",
    "editor.replace_line",
    "editor.delete_line",
    "editor.clear",
    "code.check",
    "app.help",
    "auth.go_signin",
    "auth.go_signup",
    "auth.signout",
]

VALID_ACTION_NAMES: tuple[str, ...] = get_args(ActionName)
_VALID_ACTION_SET: frozenset[str] = frozenset(VALID_ACTION_NAMES)

_ROUTER_PROMPT_PATH = Path(__file__).parent / "prompts" / "action_router.md"
_router_prompt_cache: tuple[int, str] | None = None


def _load_router_prompt() -> str:
    global _router_prompt_cache
    mtime = _ROUTER_PROMPT_PATH.stat().st_mtime_ns
    if _router_prompt_cache is None or _router_prompt_cache[0] != mtime:
        text = _ROUTER_PROMPT_PATH.read_text(encoding="utf-8").strip()
        _router_prompt_cache = (mtime, text)
    return _router_prompt_cache[1]


ROUTER_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "actions": {
            "type": "array",
            "minItems": 1,
            "maxItems": 4,
            "items": {
                "type": "object",
                "properties": {
                    "type": {"type": "string", "enum": list(VALID_ACTION_NAMES)},
                    "params": {"type": "object"},
                },
                "required": ["type"],
            },
        },
        "spoken_response": {"type": "string"},
    },
    "required": ["actions", "spoken_response"],
}


class AssistantAction(BaseModel):
    type: ActionName
    params: dict[str, Any] = Field(default_factory=dict)


class AppLessonSummary(BaseModel):
    id: str
    title: str
    module_title: str = ""
    file: str = ""


class AppStateContext(BaseModel):
    view: str = "workspace"
    active_lesson_id: str | None = None
    active_lesson_title: str = ""
    lesson_tab: str = "script"
    active_file: str = ""
    cursor_line: int = 1
    audio_playing: bool = False
    available_lessons: list[AppLessonSummary] = Field(default_factory=list)


class AssistantRouteRequest(BaseModel):
    utterance: str = Field(min_length=1)
    app_state: AppStateContext = Field(default_factory=AppStateContext)


class AssistantRouteResponse(BaseModel):
    actions: list[AssistantAction]
    spoken_response: str = ""
    source: Literal["fast-path", "llm", "fallback"] = "fast-path"
    model: str | None = None


_RE_WAKE_PREFIX = re.compile(
    r"^\s*(?:(?:hey|hi|okay|ok|hello|yo|a)[\s,]+)?(?:vision|mission|version|pigeon|fishing)\b[\s,.:;!?-]*",
    re.IGNORECASE,
)


def strip_wake_phrase(text: str) -> str:
    """Remove a leading wake phrase such as 'Hey, Vision,' from an utterance."""
    if not text:
        return ""
    stripped = _RE_WAKE_PREFIX.sub("", text.strip(), count=1).strip()
    return stripped


def _normalize(text: str) -> str:
    lowered = text.lower().strip()
    lowered = re.sub(r"[?!.,;:'\"-]+", " ", lowered)
    return re.sub(r"\s+", " ", lowered).strip()


_RE_COMPOUND_JOINER = re.compile(r"\b(?:and then|then|and)\b", re.IGNORECASE)
_SINGLE_COMPOUND_EXCEPTIONS = (
    "break and continue",
    "stop and quiet",
    "pause and quiet",
)
_RE_CONCEPTUAL_PREFIX = re.compile(
    r"^(?:what is|what s|what does|what are|why|how do|how does|explain|can you explain|tell me about)\b"
)
_RE_NON_CONCEPTUAL_EXCEPTION = re.compile(
    r"\b(?:on line \d+|this lesson|the output|did it print|lesson am i|lessons|can i say|can you do)\b"
)


def _looks_compound(norm: str) -> bool:
    if any(exc in norm for exc in _SINGLE_COMPOUND_EXCEPTIONS):
        return False
    if not _RE_COMPOUND_JOINER.search(norm):
        return False
    parts = [p.strip() for p in _RE_COMPOUND_JOINER.split(norm) if p.strip()]
    return len(parts) >= 2 and all(len(p.split()) >= 1 for p in parts)


def _match_lesson(query: str, app_state: AppStateContext) -> AppLessonSummary | None:
    lessons = app_state.available_lessons
    if not lessons:
        lessons = [
            AppLessonSummary(
                id=l["id"],
                title=l["title"],
                module_title=l.get("module_title", ""),
                file=l.get("file", ""),
            )
            for l in get_all_lessons()
        ]

    q = _normalize(query)
    if not q:
        return None

    alias_map = {
        "getting started": "getting-started",
        "welcome": "getting-started",
        "lesson 0": "getting-started",
        "lesson zero": "getting-started",
        "for loop": "for-loop",
        "for loops": "for-loop",
        "for each": "for-each-loop",
        "foreach": "for-each-loop",
        "while": "while-loop",
        "while loop": "while-loop",
        "nested": "nested-loops",
        "nested loop": "nested-loops",
        "nested loops": "nested-loops",
        "break": "loop-control",
        "continue": "loop-control",
        "break and continue": "loop-control",
        "loop control": "loop-control",
        "variable": "variables",
        "variables": "variables",
    }
    for alias, target_id in alias_map.items():
        if alias in q:
            for item in lessons:
                if item.id == target_id:
                    return item

    for item in lessons:
        title_norm = _normalize(item.title)
        id_norm = _normalize(item.id.replace("-", " "))
        if q == title_norm or q == id_norm or q in title_norm or title_norm in q:
            return item

    return None


def _fast_resp(
    actions: list[tuple[ActionName, dict[str, Any]]],
    spoken: str = "",
) -> AssistantRouteResponse:
    return AssistantRouteResponse(
        actions=[AssistantAction(type=t, params=p) for t, p in actions],
        spoken_response=spoken,
        source="fast-path",
    )


def match_fast_path(
    utterance: str,
    app_state: AppStateContext,
) -> AssistantRouteResponse | None:
    """
    Match common deterministic commands in <10ms without invoking the LLM.
    Returns None when the utterance should go to the LLM structured router.
    """
    cleaned = strip_wake_phrase(utterance)
    norm = _normalize(cleaned)
    if not norm:
        return None

    if _looks_compound(norm):
        return None

    # 1. Global silence / stop
    if re.fullmatch(r"(stop|quiet|be quiet|shut up|silence|hush|cancel|never mind|nevermind)", norm):
        return _fast_resp([("audio.stop", {}), ("tutor.stop", {})], "")

    # 2. Auth & signout
    if re.fullmatch(r"(please\s+)?(sign out|log out|logout)", norm):
        return _fast_resp([("auth.signout", {})], "Signing you out.")
    if app_state.view in {"signin", "signup"}:
        if re.search(r"\b(create account|create an account|sign up|register)\b", norm):
            return _fast_resp([("auth.go_signup", {})], "Opening create account.")
        if re.search(r"\b(sign in|log in|login|back to sign in)\b", norm):
            return _fast_resp([("auth.go_signin", {})], "Opening sign in.")

    # 3. Lesson audio controls
    if re.fullmatch(r"(pause|pause audio|pause recording|pause the lesson|pause lesson)", norm) or re.search(
        r"\bpause\s+(the\s+)?(lesson|recording|audio|record|playback)\b", norm
    ):
        return _fast_resp([("audio.pause", {})], "Paused lesson audio.")

    if re.search(r"\bstop\s+(the\s+)?(lesson|recording|audio|record|playback)\b", norm):
        return _fast_resp([("audio.stop", {})], "Stopped lesson recording.")

    if re.fullmatch(r"(play|resume)", norm) or re.search(
        r"\b(play|resume|start|continue)\s+(the\s+)?(lesson|recording|audio|record)\b", norm
    ):
        return _fast_resp([("audio.play", {})], "")

    if re.search(r"\b(replay|restart|start over|play again|from the beginning)\b", norm):
        return _fast_resp([("audio.replay", {})], "")

    seek_match = re.search(
        r"\b(skip|jump|fast forward|forward|rewind|go back|back)\s+(\d+)\s*(?:sec|second|seconds)?\b",
        norm,
    )
    if seek_match:
        direction, amount_str = seek_match.group(1), seek_match.group(2)
        seconds = int(amount_str)
        if direction in {"rewind", "go back", "back"}:
            seconds = -seconds
        return _fast_resp([("audio.seek_relative", {"seconds": seconds})], "")

    if re.fullmatch(r"(rewind|go back a bit|skip back)", norm):
        return _fast_resp([("audio.seek_relative", {"seconds": -15})], "")
    if re.fullmatch(r"(skip ahead|fast forward|skip forward)", norm):
        return _fast_resp([("audio.seek_relative", {"seconds": 15})], "")

    if re.fullmatch(r"(mute|mute audio|mute lesson|mute the lesson)", norm):
        return _fast_resp([("audio.mute", {})], "Lesson audio muted.")
    if re.fullmatch(r"(unmute|unmute audio|unmute lesson|unmute the lesson)", norm):
        return _fast_resp([("audio.unmute", {})], "Lesson audio unmuted.")

    audio_speed_match = re.search(
        r"\b(?:lesson|audio|recording)\s+(?:speed\s+)?(faster|slower|normal|0\.75|1\.25|1\.5)\b",
        norm,
    )
    if audio_speed_match:
        val = audio_speed_match.group(1)
        rate_map = {"slower": 0.75, "normal": 1.0, "faster": 1.25}
        rate = rate_map.get(val) or float(val)
        return _fast_resp([("audio.set_speed", {"rate": rate})], f"Lesson speed set to {rate}x.")

    # 4. Lesson navigation
    if re.search(r"\b(next lesson|next item|move to (?:the )?next|go to (?:the )?next)\b", norm):
        return _fast_resp([("lesson.next", {})], "")
    if re.search(r"\b(previous lesson|previous item|last lesson|go back (?:to )?(?:the )?previous)\b", norm):
        return _fast_resp([("lesson.previous", {})], "")

    # 5. Tabs
    if re.fullmatch(r"(practice|practice task|code editor)", norm) or re.search(
        r"\b(go to|open|switch to|show)\s+(?:the\s+)?(practice|practice task|coding|code editor|exercise)\b",
        norm,
    ):
        return _fast_resp([("tab.practice", {})], "")

    if re.fullmatch(r"(script|lesson script)", norm) or re.search(
        r"\b(go to|open|switch to|show|back to)\s+(?:the\s+)?(script|lesson script|reading)\b",
        norm,
    ):
        return _fast_resp([("tab.script", {})], "")

    # 6. Files & editor focus
    file_match = re.search(r"\b(?:open|switch to)\s+(trial(?:\.py)?|test(?:\.py)?|[a-z_]+\.py)\b", norm)
    if file_match:
        fname = file_match.group(1)
        if not fname.endswith(".py"):
            fname = f"{fname}.py"
        return _fast_resp([("file.open", {"file_name": fname})], "")

    if re.search(r"\b(?:focus|go to)\s+(?:the\s+)?(?:code\s+)?editor\b", norm):
        return _fast_resp([("editor.focus", {})], "")

    # 7. Code & output
    if re.fullmatch(r"(run|execute)", norm) or re.search(
        r"\b(run|execute)\s+(?:my\s+|the\s+)?(code|file|program|script)\b", norm
    ):
        return _fast_resp([("code.run", {})], "")

    if re.search(r"\b(read|speak|what is|what s|what was)\s+(?:the\s+|my\s+)?output\b", norm) or "what did it print" in norm:
        return _fast_resp([("code.read_output", {})], "")

    line_match = re.search(r"\b(?:read|what is on|what s on|check)\s+line\s+(\d+)\b", norm)
    if line_match:
        return _fast_resp([("code.read_line", {"line": int(line_match.group(1))})], "")

    if re.search(r"\b(read|speak)\s+(?:my\s+|all\s+|the\s+)?(code|file)\b", norm):
        return _fast_resp([("code.read_all", {})], "")

    if re.fullmatch(r"(save)", norm) or re.search(r"\bsave\s+(?:my\s+|the\s+)?(code|draft|file|work)\b", norm):
        return _fast_resp([("code.save", {})], "")

    if re.search(r"\b(reset|restore)\s+(?:my\s+|the\s+)?(code|starter code|file)\b", norm):
        return _fast_resp([("code.reset", {})], "")

    # 8. Orientation & help
    if re.search(r"\b(where am i|what lesson am i on|current lesson|which lesson)\b", norm):
        return _fast_resp([("lesson.where_am_i", {})], "")
    if re.search(r"\b(list lessons|what lessons|available lessons|show lessons)\b", norm):
        return _fast_resp([("lesson.list", {})], "")
    if re.fullmatch(r"(help|commands|voice commands)", norm) or re.search(
        r"\b(what can i say|what can you do|help me navigate)\b", norm
    ):
        return _fast_resp([("app.help", {})], "")

    # 9. Tutor & voice speed
    if re.fullmatch(r"(repeat|repeat that|say that again|what did you say)", norm):
        return _fast_resp([("tutor.repeat", {})], "")
    if re.search(r"\b(teach me|walk me through|explain this lesson)\b", norm):
        return _fast_resp([("tutor.teach", {})], "")

    tutor_speed_match = re.search(r"\b(?:speak|talk|voice)\s+(slower|slow|calm|normal|faster)\b", norm)
    if tutor_speed_match:
        raw_rate = tutor_speed_match.group(1)
        rate = "slow" if raw_rate in {"slow", "slower"} else ("normal" if raw_rate in {"normal", "faster"} else "calm")
        return _fast_resp([("tutor.set_speed", {"rate": rate})], f"Tutor voice speed set to {rate}.")

    # 9b. 2-way lesson example, practice narration, dictation & code check
    if re.search(
        r"\b(explain (?:the )?example|what does (?:the )?example do|example explanation|first way|way one|way 1)\b",
        norm,
    ):
        return _fast_resp([("example.explain", {})], "")

    if re.search(
        r"\b(read (?:the )?example syntax|read example word by word|example syntax|syntax word by word|second way|way two|way 2)\b",
        norm,
    ):
        return _fast_resp([("example.read_syntax", {})], "")

    if re.search(
        r"\b(read (?:the )?example|play (?:the )?example|listen to (?:the )?example|both ways)\b",
        norm,
    ):
        return _fast_resp([("example.read_both", {})], "")

    if re.search(
        r"\b(read (?:the )?practice(?: task)?|repeat (?:the )?practice(?: task)?)\b",
        norm,
    ):
        return _fast_resp([("practice.read", {})], "")

    if re.search(
        r"\b(start dictating|start dictation|dictation mode|dictate code|begin dictating)\b",
        norm,
    ):
        return _fast_resp([("editor.start_dictation", {})], "")

    if re.search(
        r"\b(stop dictating|stop dictation|exit dictation|finish dictating|done dictating)\b",
        norm,
    ):
        return _fast_resp([("editor.stop_dictation", {})], "")

    replace_line_match = re.match(
        r"^\s*replace\s+line\s+(\d+)\s+with\s+(.+)$",
        cleaned,
        re.IGNORECASE,
    )
    if replace_line_match:
        return _fast_resp(
            [
                (
                    "editor.replace_line",
                    {
                        "line": int(replace_line_match.group(1)),
                        "utterance": replace_line_match.group(2).strip(),
                    },
                )
            ],
            "",
        )

    dictate_line_match = re.match(
        r"^\s*(?:dictate|write\s+line|type\s+line|add\s+line)\s+(.+)$",
        cleaned,
        re.IGNORECASE,
    )
    if dictate_line_match:
        return _fast_resp(
            [("editor.dictate_line", {"utterance": dictate_line_match.group(1).strip()})],
            "",
        )

    delete_num_match = re.fullmatch(r"(?:delete|remove)\s+line\s+(\d+)", norm)
    if delete_num_match:
        return _fast_resp(
            [("editor.delete_line", {"line": int(delete_num_match.group(1))})],
            "",
        )
    if re.search(r"\b(delete last line|undo last line|undo line|remove last line)\b", norm):
        return _fast_resp([("editor.delete_line", {"line": None})], "")

    if re.search(r"\b(clear (?:the |my )?editor|clear (?:my |the )?code|empty (?:the )?editor)\b", norm):
        return _fast_resp([("editor.clear", {})], "")

    if re.search(
        r"\b(check (?:my |the )?code|check (?:my |the )?answer|verify (?:my |the )?code|is my code right)\b",
        norm,
    ):
        return _fast_resp([("code.check", {})], "")

    # 10. Open specific lesson by name
    open_lesson_match = re.search(
        r"\b(?:open|go to|switch to|start|show)\s+(?:the\s+)?(.+?)(?:\s+lesson)?$", norm
    )
    if open_lesson_match:
        candidate = _match_lesson(open_lesson_match.group(1), app_state)
        if candidate is not None:
            return _fast_resp([("lesson.open", {"lesson_id": candidate.id})], "")

    # 11. Clearly conceptual Python questions skip the LLM router and go straight to tutor.ask
    if _RE_CONCEPTUAL_PREFIX.search(norm) and not _RE_NON_CONCEPTUAL_EXCEPTION.search(norm):
        return _fast_resp([("tutor.ask", {"question": cleaned})], "")

    return None


def _build_router_messages(utterance: str, app_state: AppStateContext) -> list[dict[str, str]]:
    lessons = app_state.available_lessons
    if not lessons:
        lessons = [
            AppLessonSummary(id=l["id"], title=l["title"])
            for l in get_all_lessons()
        ]
    lessons_summary = ", ".join(f"{l.id}: {l.title}" for l in lessons)
    state_block = (
        f"[AppState]\n"
        f"view={app_state.view}\n"
        f"active_lesson_id={app_state.active_lesson_id or 'none'}\n"
        f"active_lesson_title={app_state.active_lesson_title or 'none'}\n"
        f"lesson_tab={app_state.lesson_tab}\n"
        f"active_file={app_state.active_file}\n"
        f"cursor_line={app_state.cursor_line}\n"
        f"audio_playing={app_state.audio_playing}\n"
        f"available_lessons=[{lessons_summary}]\n\n"
        f"[Utterance]\n"
        f"{utterance}"
    )
    return [
        {"role": "system", "content": _load_router_prompt()},
        {"role": "user", "content": state_block},
    ]


def _parse_router_payload(raw_content: str, fallback_question: str, model: str) -> AssistantRouteResponse:
    text = (raw_content or "").strip()
    # Strip markdown code fences if a model ignores schema formatting
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.DOTALL).strip()
    data = json.loads(text)
    raw_actions = data.get("actions") or []
    valid_actions: list[AssistantAction] = []
    for item in raw_actions[:4]:
        if not isinstance(item, dict):
            continue
        action_type = item.get("type")
        if action_type in _VALID_ACTION_SET:
            params = item.get("params") if isinstance(item.get("params"), dict) else {}
            valid_actions.append(AssistantAction(type=action_type, params=params))

    if not valid_actions:
        return AssistantRouteResponse(
            actions=[AssistantAction(type="tutor.ask", params={"question": fallback_question})],
            spoken_response="",
            source="fallback",
            model=model,
        )

    spoken = clean_for_speech(str(data.get("spoken_response") or ""))
    if any(a.type in {"tutor.ask", "tutor.stop"} for a in valid_actions):
        spoken = ""

    return AssistantRouteResponse(
        actions=valid_actions,
        spoken_response=spoken,
        source="llm",
        model=model,
    )


def route_utterance(
    request: AssistantRouteRequest,
    *,
    client_factory: Callable[[], Any],
    model: str,
    chat_fn: Callable[[Any, str, list[dict[str, str]], dict], tuple[Any, dict]],
    is_qwen3_fn: Callable[[str], bool],
    keep_alive: str = "30m",
    num_gpu: int | None = None,
) -> AssistantRouteResponse:
    """Route a voice utterance through Tier 1 fast-path or Tier 2 Ollama structured output."""
    cleaned = strip_wake_phrase(request.utterance)
    if not cleaned:
        return AssistantRouteResponse(
            actions=[AssistantAction(type="app.help", params={})],
            spoken_response="I am listening. How can I help?",
            source="fast-path",
        )

    fast = match_fast_path(cleaned, request.app_state)
    if fast is not None:
        return fast

    messages = _build_router_messages(cleaned, request.app_state)
    options: dict[str, Any] = {"temperature": 0.1, "num_predict": 256}
    if num_gpu is not None:
        options["num_gpu"] = num_gpu

    base_kwargs: dict[str, Any] = {
        "options": options,
        "keep_alive": keep_alive,
        "format": ROUTER_JSON_SCHEMA,
    }
    if is_qwen3_fn(model):
        base_kwargs["think"] = False

    try:
        client = client_factory()
        try:
            resp, _ = chat_fn(client, model, messages, base_kwargs)
        except Exception:
            # Retry with simple format="json" if schema format is rejected by Ollama
            json_kwargs = {**base_kwargs, "format": "json"}
            resp, _ = chat_fn(client, model, messages, json_kwargs)

        raw_content = getattr(resp.message, "content", "") or ""
        return _parse_router_payload(raw_content, cleaned, model)
    except Exception:
        return AssistantRouteResponse(
            actions=[AssistantAction(type="tutor.ask", params={"question": cleaned})],
            spoken_response="",
            source="fallback",
            model=model,
        )
