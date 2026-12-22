"""
code_dictation.py – Hybrid voice-to-Python line dictation engine for BlindCode.

Converts a blind student's spoken Python line (e.g.,
"indent four spaces print open parenthesis number close parenthesis")
into exact, indented Python code using:
  1. A fast deterministic spoken-syntax converter + Whisper homophone fixer.
  2. AST validation for the resulting single Python line.
  3. An optional Ollama (qwen2.5-coder:1.5b) structured JSON fallback when the
     deterministic result is not syntactically valid Python.

Also provides ``code_line_to_spoken_syntax`` so Vision reads back every line
word-by-word with indentation and symbols explicitly pronounced.
"""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path
from typing import Any, Callable, Literal

from pydantic import BaseModel, Field

from app.action_router import strip_wake_phrase

_DICTATION_PROMPT_PATH = Path(__file__).parent / "prompts" / "code_dictation_system.md"
_dictation_prompt_cache: tuple[int, str] | None = None


def _load_dictation_prompt() -> str:
    global _dictation_prompt_cache
    mtime = _DICTATION_PROMPT_PATH.stat().st_mtime_ns
    if _dictation_prompt_cache is None or _dictation_prompt_cache[0] != mtime:
        text = _DICTATION_PROMPT_PATH.read_text(encoding="utf-8").strip()
        _dictation_prompt_cache = (mtime, text)
    return _dictation_prompt_cache[1]


class DictateCodeRequest(BaseModel):
    utterance: str = Field(min_length=1)
    lesson_id: str | None = None
    existing_code: str = ""
    target_line: int | None = None


class DictateCodeResponse(BaseModel):
    code_line: str
    indent_spaces: int
    spoken_syntax: str
    spoken_confirmation: str
    warning: str | None = None
    source: Literal["deterministic", "llm"] = "deterministic"


# ---------------------------------------------------------------------------
# Code -> Spoken Syntax (for Piper TTS line-by-line feedback)
# ---------------------------------------------------------------------------

_MULTI_OP_WORDS = {
    "==": "equals equals",
    "!=": "not equals",
    ">=": "greater than or equal to",
    "<=": "less than or equal to",
    "+=": "plus equals",
    "-=": "minus equals",
    "*=": "times equals",
}

_SINGLE_CHAR_WORDS = {
    "(": "open parenthesis",
    ")": "close parenthesis",
    "[": "open square bracket",
    "]": "close square bracket",
    ":": "colon",
    ",": "comma",
    "=": "equals",
    ">": "greater than",
    "<": "less than",
    "+": "plus",
    "-": "minus",
    "*": "times",
    "/": "divided by",
    "%": "modulo",
}

_TOKEN_RE = re.compile(
    r'"[^"]*"|\'[^\']*\'|==|!=|>=|<=|\+=|-=|\*=|[()\[\]:,=><+\-*/%]|[A-Za-z_]\w*|\d+(?:\.\d+)?'
)


def _pronounce_identifier(token: str) -> str:
    if "_" in token:
        parts = [p for p in token.split("_") if p]
        if parts:
            return " underscore ".join(parts)
        return "underscore"
    return token


def code_line_to_spoken_syntax(code_line: str) -> str:
    """
    Convert a single Python line into an explicit word-by-word spoken reading
    suitable for blind students and Piper TTS.
    """
    if not code_line or not code_line.strip():
        return "blank line"

    leading = re.match(r"^[ \t]*", code_line).group(0)
    indent_spaces = len(leading.replace("\t", "    "))
    stripped = code_line.strip()

    spoken_tokens: list[str] = []
    if indent_spaces > 0:
        spoken_tokens.append(f"indent {indent_spaces} spaces")

    for match in _TOKEN_RE.finditer(stripped):
        tok = match.group(0)
        if tok.startswith('"') and tok.endswith('"') and len(tok) >= 2:
            spoken_tokens.append("double quote")
            inner = tok[1:-1]
            if inner:
                spoken_tokens.append(inner)
            spoken_tokens.append("double quote")
        elif tok.startswith("'") and tok.endswith("'") and len(tok) >= 2:
            spoken_tokens.append("single quote")
            inner = tok[1:-1]
            if inner:
                spoken_tokens.append(inner)
            spoken_tokens.append("single quote")
        elif tok in _MULTI_OP_WORDS:
            spoken_tokens.append(_MULTI_OP_WORDS[tok])
        elif tok in _SINGLE_CHAR_WORDS:
            spoken_tokens.append(_SINGLE_CHAR_WORDS[tok])
        else:
            spoken_tokens.append(_pronounce_identifier(tok))

    return ", ".join(spoken_tokens)


# ---------------------------------------------------------------------------
# AST Validation
# ---------------------------------------------------------------------------

_BLOCK_STARTERS = ("for ", "while ", "if ", "elif ", "else", "def ", "class ")


def validate_python_line(code_line: str) -> tuple[bool, str | None]:
    """
    Validate a single Python line (ignoring leading indentation) using ast.parse.
    Returns (is_valid, friendly_warning_or_none).
    """
    stripped = (code_line or "").strip()
    if not stripped or stripped.startswith("#"):
        return True, None

    if stripped in {"break", "continue"}:
        candidate = f"while True:\n    {stripped}"
    elif stripped.endswith(":"):
        candidate = f"{stripped}\n    pass"
    elif stripped == "else":
        return False, "Missing a colon at the end of else."
    else:
        candidate = stripped

    try:
        ast.parse(candidate)
        return True, None
    except SyntaxError:
        if any(stripped.startswith(prefix) for prefix in _BLOCK_STARTERS) and not stripped.endswith(":"):
            return False, "Remember to end this line with a colon."
        if stripped.count("(") != stripped.count(")"):
            return False, "Check that your open and close parentheses match."
        if stripped.count("[") != stripped.count("]"):
            return False, "Check that your open and close square brackets match."
        if stripped.count('"') % 2 != 0 or stripped.count("'") % 2 != 0:
            return False, "Check that your quotation marks are opened and closed."
        return False, "This line has a Python syntax issue. Please check the words and symbols."


# ---------------------------------------------------------------------------
# Deterministic Spoken -> Python Converter
# ---------------------------------------------------------------------------

_NUMBER_WORDS = {
    "zero": "0",
    "one": "1",
    "two": "2",
    "three": "3",
    "four": "4",
    "five": "5",
    "six": "6",
    "seven": "7",
    "eight": "8",
    "nine": "9",
    "ten": "10",
    "eleven": "11",
    "twelve": "12",
    "thirteen": "13",
    "fourteen": "14",
    "fifteen": "15",
    "sixteen": "16",
    "seventeen": "17",
    "eighteen": "18",
    "nineteen": "19",
    "twenty": "20",
}

# Ordered longest-phrase first so compound operators match before single words.
_SPOKEN_SYMBOLS: tuple[tuple[str, str], ...] = (
    ("greater than or equal to", ">="),
    ("less than or equal to", "<="),
    ("open square bracket", "["),
    ("close square bracket", "]"),
    ("left square bracket", "["),
    ("right square bracket", "]"),
    ("open parenthesis", "("),
    ("close parenthesis", ")"),
    ("left parenthesis", "("),
    ("right parenthesis", ")"),
    ("open bracket", "["),
    ("close bracket", "]"),
    ("open paren", "("),
    ("close paren", ")"),
    ("is equal to", "=="),
    ("not equal to", "!="),
    ("double equals", "=="),
    ("equals equals", "=="),
    ("equal equal", "=="),
    ("not equals", "!="),
    ("greater than", ">"),
    ("less than", "<"),
    ("plus equals", "+="),
    ("minus equals", "-="),
    ("times equals", "*="),
    ("multiplied by", "*"),
    ("divided by", "/"),
    ("double quotes", '"'),
    ("double quote", '"'),
    ("single quote", "'"),
    ("quotes", '"'),
    ("quote", '"'),
    ("underscore", "_"),
    ("colon", ":"),
    ("comma", ","),
    ("equals", "="),
    ("equal", "="),
    ("plus", "+"),
    ("minus", "-"),
    ("times", "*"),
    ("modulo", "%"),
)

_INDENT_PATTERNS: tuple[tuple[re.Pattern[str], int], ...] = (
    (re.compile(r"\b(?:indent\s+(?:eight|8)\s+spaces?|double\s+indent|two\s+tabs?)\b[,\s]*", re.I), 8),
    (re.compile(r"\b(?:indent\s+(?:four|4)\s+spaces?|one\s+tab|indent|tab)\b[,\s]*", re.I), 4),
    (re.compile(r"\b(?:no\s+indent|unindent|dedent|zero\s+spaces?)\b[,\s]*", re.I), 0),
)

_LEADING_FILLER_RE = re.compile(
    r"^\s*(?:(?:write|type|dictate|enter|insert|put)\s+(?:line\s+\d+\s+)?|add\s+line\s+(?:\d+\s+)?|line\s+\d+\s*[:,-]?\s*)",
    re.I,
)


def _replace_number_words_outside_quotes(text: str) -> str:
    """Convert small spoken number words to digits outside quoted strings."""
    parts = re.split(r'("[^"]*"|\'[^\']*\')', text)
    num_re = re.compile(r"\b(" + "|".join(_NUMBER_WORDS.keys()) + r")\b", re.I)

    out: list[str] = []
    for idx, part in enumerate(parts):
        if idx % 2 == 1:
            # Inside a quoted string literal — leave untouched.
            out.append(part)
        else:
            out.append(num_re.sub(lambda m: _NUMBER_WORDS[m.group(1).lower()], part))
    return "".join(out)


def _normalize_python_spacing(text: str) -> str:
    """Normalize whitespace around Python punctuation and operators outside strings."""
    # Trim spaces immediately inside newly constructed double/single quotes.
    text = re.sub(r'"\s*([^"]*?)\s*"', lambda m: f'"{m.group(1).strip()}"', text)
    text = re.sub(r"'\s*([^']*?)\s*'", lambda m: f"'{m.group(1).strip()}'", text)

    parts = re.split(r'("[^"]*"|\'[^\']*\')', text)
    normalized: list[str] = []
    for idx, part in enumerate(parts):
        if idx % 2 == 1:
            normalized.append(part)
            continue

        seg = re.sub(r"\s+", " ", part)
        # Join snake_case underscores.
        seg = re.sub(r"\s*_\s*", "_", seg)
        # Remove spaces before closing/opening call brackets and punctuation.
        seg = re.sub(r"\s+([()\[\],:])", r"\1", seg)
        # Remove spaces right after opening delimiters.
        seg = re.sub(r"([(\[])\s+", r"\1", seg)
        # Ensure single space after comma.
        seg = re.sub(r",(?!\s|$)", ", ", seg)
        # Single spaces around compound and single binary operators.
        seg = re.sub(r"\s*(==|!=|>=|<=|\+=|-=|\*=)\s*", r" \1 ", seg)
        # Single = not part of compound ops.
        seg = re.sub(r"(?<![=!<>+\-*])\s*=\s*(?!=)", " = ", seg)
        # Single > or < not part of >= or <=.
        seg = re.sub(r"\s*([><])\s*(?!=)", r" \1 ", seg)
        # Arithmetic operators + - * / % when not part of += -= *=
        seg = re.sub(r"(?<![+\-*])\s*([+\-*/%])\s*(?!=)", r" \1 ", seg)
        seg = re.sub(r"[ \t]{2,}", " ", seg)
        normalized.append(seg)

    result = "".join(normalized)
    # Clean any stray space before comma/colon/closing paren created at quote boundaries.
    result = re.sub(r"\s+([,:\)\]])", r"\1", result)
    result = re.sub(r"([\(\[])\s+", r"\1", result)
    result = re.sub(r",(?!\s|$)", ", ", result)
    return result.strip()


def _lowercase_python_keywords(text: str) -> str:
    """Lowercase leading/standalone Python keywords STT often capitalizes."""
    keywords = ("for", "in", "range", "while", "if", "elif", "else", "continue", "break", "print")
    parts = re.split(r'("[^"]*"|\'[^\']*\')', text)
    kw_re = re.compile(r"\b(" + "|".join(keywords) + r")\b", re.I)
    out: list[str] = []
    for idx, part in enumerate(parts):
        if idx % 2 == 1:
            out.append(part)
        else:
            out.append(kw_re.sub(lambda m: m.group(1).lower(), part))
    return "".join(out)


def deterministic_spoken_to_python(
    utterance: str,
    existing_code: str = "",
) -> tuple[str, int, bool]:
    """
    Convert a spoken dictation utterance into a single Python code line.

    Returns ``(code_line, indent_spaces, is_valid)``.
    """
    cleaned = strip_wake_phrase(utterance or "")
    cleaned = cleaned.strip().rstrip(".!?")
    cleaned = _LEADING_FILLER_RE.sub("", cleaned).strip()

    # Extract explicit indentation before replacing symbol words.
    indent_spaces = 0
    for pattern, spaces in _INDENT_PATTERNS:
        if pattern.search(cleaned):
            indent_spaces = spaces
            cleaned = pattern.sub("", cleaned, count=1).strip()
            break

    # Fix common Whisper Python homophones.
    cleaned = re.sub(r"^\s*four\s+([A-Za-z_]\w*)\s+in\b", r"for \1 in", cleaned, flags=re.I)
    cleaned = re.sub(r"\bin\s+ranged\b", "in range", cleaned, flags=re.I)
    cleaned = re.sub(r"\bprince\s+(?=open\s+paren|\()", "print ", cleaned, flags=re.I)
    cleaned = re.sub(r"\bfor\s+loop\s+", "for ", cleaned, flags=re.I)

    # Remove verbal separators like commas inserted by Whisper between dictated tokens
    # only if the student didn't literally say "comma" or we protect explicit word "comma".
    # Replace Whisper punctuation commas ONLY when not inside quotes:
    # We replace spoken "comma" after converting raw Whisper punctuation.
    cleaned = cleaned.replace(",", " ")

    # Replace spoken syntax phrases with Python symbols (longest first).
    for phrase, symbol in _SPOKEN_SYMBOLS:
        pattern = re.compile(r"\b" + re.escape(phrase) + r"\b", re.I)
        cleaned = pattern.sub(f" {symbol} ", cleaned)

    # Convert small number words outside quotes (after "for" homophone fix).
    cleaned = _replace_number_words_outside_quotes(cleaned)
    cleaned = _lowercase_python_keywords(cleaned)
    normalized = _normalize_python_spacing(cleaned)

    code_line = f"{' ' * indent_spaces}{normalized}" if normalized else ""
    if not normalized:
        return "", indent_spaces, False

    is_valid, _warning = validate_python_line(code_line)
    return code_line, indent_spaces, is_valid


def _previous_non_empty_ends_with_colon(existing_code: str) -> bool:
    for line in reversed((existing_code or "").splitlines()):
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            return stripped.endswith(":")
    return False


def _parse_llm_dictation(raw_content: str) -> tuple[str, int, str | None] | None:
    text = (raw_content or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.DOTALL).strip()
    data = json.loads(text)
    raw_line = str(data.get("code_line") or "").splitlines()
    code_content = raw_line[0] if raw_line else ""
    if not code_content.strip():
        return None
    indent_raw = data.get("indent_spaces", 0)
    try:
        indent_spaces = max(0, int(indent_raw))
    except (TypeError, ValueError):
        indent_spaces = len(re.match(r"^[ \t]*", code_content).group(0).replace("\t", "    "))
    code_line = f"{' ' * indent_spaces}{code_content.strip()}"
    warning = str(data.get("warning") or "").strip() or None
    return code_line, indent_spaces, warning


def dictate_code_line(
    request: DictateCodeRequest,
    *,
    client_factory: Callable[[], Any],
    model: str,
    chat_fn: Callable[[Any, str, list[dict[str, str]], dict], tuple[Any, dict]],
    is_qwen3_fn: Callable[[str], bool],
    keep_alive: str = "30m",
    num_gpu: int | None = None,
) -> DictateCodeResponse:
    """
    Convert a spoken dictation utterance to a Python line using the fast
    deterministic converter first, falling back to Ollama qwen2.5-coder:1.5b
    when the result is not syntactically valid Python.
    """
    code_line, indent_spaces, is_valid = deterministic_spoken_to_python(
        request.utterance, request.existing_code
    )
    warning: str | None = None
    source: Literal["deterministic", "llm"] = "deterministic"

    if is_valid and code_line:
        if indent_spaces == 0 and _previous_non_empty_ends_with_colon(request.existing_code):
            warning = (
                "Note: the previous line ended with a colon, "
                "so this line may need four spaces of indentation."
            )
    else:
        # Fallback to Ollama structured JSON conversion.
        _, det_warning = validate_python_line(code_line)
        warning = det_warning
        context_payload = {
            "utterance": request.utterance,
            "existing_code": request.existing_code,
            "deterministic_guess": code_line,
        }
        messages = [
            {"role": "system", "content": _load_dictation_prompt()},
            {"role": "user", "content": json.dumps(context_payload, ensure_ascii=False)},
        ]
        options: dict[str, Any] = {"temperature": 0.0, "num_predict": 160}
        if num_gpu is not None:
            options["num_gpu"] = num_gpu
        kwargs: dict[str, Any] = {
            "options": options,
            "keep_alive": keep_alive,
            "format": "json",
        }
        if is_qwen3_fn(model):
            kwargs["think"] = False

        try:
            client = client_factory()
            resp, _ = chat_fn(client, model, messages, kwargs)
            raw_content = getattr(resp.message, "content", "") or ""
            parsed = _parse_llm_dictation(raw_content)
            if parsed is not None:
                code_line, indent_spaces, warning = parsed
                source = "llm"
                llm_valid, llm_syntax_warning = validate_python_line(code_line)
                if not llm_valid and not warning:
                    warning = llm_syntax_warning
        except Exception:
            # Keep deterministic candidate + warning if Ollama is unavailable.
            pass

    spoken_syntax = code_line_to_spoken_syntax(code_line)
    if warning:
        spoken_confirmation = f"{spoken_syntax}. {warning}"
    else:
        spoken_confirmation = spoken_syntax

    return DictateCodeResponse(
        code_line=code_line,
        indent_spaces=indent_spaces,
        spoken_syntax=spoken_syntax,
        spoken_confirmation=spoken_confirmation,
        warning=warning,
        source=source,
    )
