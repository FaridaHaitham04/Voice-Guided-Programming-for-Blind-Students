"""Phase 2 QA: Spoken Code Dictation Accuracy & Pedagogical Error-Preservation Tests.

All expected Python lines are declared BEFORE running any test and are never altered.
Tests run against BOTH:
  1. deterministic_spoken_to_python (backend/app/code_dictation.py:284)
  2. Live POST /api/editor/dictate (backend/app/main.py:598)
Also tests routing/editing commands against POST /api/assistant/route and
8 flawed student utterances to check if LLM fallback silently corrects mistakes.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import httpx

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from app.code_dictation import deterministic_spoken_to_python  # noqa: E402

BASE_URL = "http://127.0.0.1:8000"

# Each tuple: (id, category, utterance, existing_code, expected_code_line)
DICTATION_CASES: list[tuple[str, str, str, str, str]] = [
    # --- 1. Every line of every lesson example (18 lines, clean spoken form) ---
    ("D01", "lesson-example", "for number in range open parenthesis one comma six close parenthesis colon", "", "for number in range(1, 6):"),
    ("D02", "lesson-example", "indent four spaces print open parenthesis number close parenthesis", "for number in range(1, 6):", "    print(number)"),
    ("D03", "lesson-example", "fruits equals open square bracket double quote apple double quote comma double quote banana double quote comma double quote cherry double quote close square bracket", "", 'fruits = ["apple", "banana", "cherry"]'),
    ("D04", "lesson-example", "for fruit in fruits colon", 'fruits = ["apple", "banana", "cherry"]', "for fruit in fruits:"),
    ("D05", "lesson-example", "indent four spaces print open parenthesis fruit close parenthesis", 'fruits = ["apple", "banana", "cherry"]\nfor fruit in fruits:', "    print(fruit)"),
    ("D06", "lesson-example", "count equals three", "", "count = 3"),
    ("D07", "lesson-example", "while count greater than zero colon", "count = 3", "while count > 0:"),
    ("D08", "lesson-example", "indent four spaces print open parenthesis count close parenthesis", "count = 3\nwhile count > 0:", "    print(count)"),
    ("D09", "lesson-example", "indent four spaces count equals count minus one", "count = 3\nwhile count > 0:\n    print(count)", "    count = count - 1"),
    ("D10", "lesson-example", "for outer in range open parenthesis one comma three close parenthesis colon", "", "for outer in range(1, 3):"),
    ("D11", "lesson-example", "indent four spaces for inner in range open parenthesis one comma four close parenthesis colon", "for outer in range(1, 3):", "    for inner in range(1, 4):"),
    ("D12", "lesson-example", "indent eight spaces print open parenthesis outer comma inner close parenthesis", "for outer in range(1, 3):\n    for inner in range(1, 4):", "        print(outer, inner)"),
    ("D13", "lesson-example", "for n in range open parenthesis one comma six close parenthesis colon", "", "for n in range(1, 6):"),
    ("D14", "lesson-example", "indent four spaces if n equals equals three colon", "for n in range(1, 6):", "    if n == 3:"),
    ("D15", "lesson-example", "indent eight spaces continue", "for n in range(1, 6):\n    if n == 3:", "        continue"),
    ("D16", "lesson-example", "indent four spaces print open parenthesis n close parenthesis", "for n in range(1, 6):\n    if n == 3:\n        continue", "    print(n)"),
    ("D17", "lesson-example", "name equals double quote Ada double quote", "", 'name = "Ada"'),
    ("D18", "lesson-example", "print open parenthesis name close parenthesis", 'name = "Ada"', "print(name)"),

    # --- 2. Exact lesson syntax_lines form (with Whisper/template commas & periods) ---
    ("D19", "lesson-syntax-verbatim", "for, number, in, range, open parenthesis, 1, comma, 6, close parenthesis, colon.", "", "for number in range(1, 6):"),
    ("D20", "lesson-syntax-verbatim", "indent four spaces, print, open parenthesis, number, close parenthesis.", "for number in range(1, 6):", "    print(number)"),
    ("D21", "lesson-syntax-verbatim", "fruits, equals, open square bracket, double quote, apple, double quote, comma, double quote, banana, double quote, comma, double quote, cherry, double quote, close square bracket.", "", 'fruits = ["apple", "banana", "cherry"]'),
    ("D22", "lesson-syntax-verbatim", "indent four spaces, if, n, equals equals, 3, colon.", "for n in range(1, 6):", "    if n == 3:"),
    ("D23", "lesson-syntax-verbatim", "name, equals, double quote, Ada, double quote.", "", 'name = "Ada"'),
    ("D24", "lesson-syntax-verbatim", "indent eight spaces, print, open parenthesis, outer, comma, inner, close parenthesis.", "for outer in range(1, 3):\n    for inner in range(1, 4):", "        print(outer, inner)"),

    # --- 3. Whisper-style punctuation, capitalization & homophones ---
    ("D25", "whisper-style", "For number in range, open parenthesis, 1, 6, close parenthesis, colon.", "", "for number in range(1, 6):"),
    ("D26", "whisper-style", "Four number in ranged open paren one comma six close paren colon.", "", "for number in range(1, 6):"),
    ("D27", "whisper-style", "Prince open parenthesis number close parenthesis.", "for number in range(1, 6):", "print(number)"),
    ("D28", "whisper-style", "While count is greater than 0, colon.", "", "while count > 0:"),
    ("D29", "whisper-style", "Indent 4 spaces, print, open parenthesis, double quote, Hello world, double quote, close parenthesis.", "for i in range(3):", '    print("Hello world")'),
    ("D30", "whisper-style", "For loop i in range open parenthesis 5 close parenthesis colon.", "", "for i in range(5):"),
    ("D31", "whisper-style", "Indent four spaces. Break.", "while True:", "    break"),
    ("D32", "whisper-style", "X equals 10.", "", "x = 10"),
    ("D33", "whisper-style", "If x is equal to 5, colon.", "", "if x == 5:"),
    ("D34", "whisper-style", "Elif x not equal to 3 colon.", "if x == 5:\n    pass", "elif x != 3:"),

    # --- 4. Symbol / keyword / indent words INSIDE strings ---
    ("D35", "inside-string", "print open parenthesis double quote one plus one double quote close parenthesis", "", 'print("one plus one")'),
    ("D36", "inside-string", 'print open parenthesis double quote hello, world double quote close parenthesis', "", 'print("hello, world")'),
    ("D37", "inside-string", "print open parenthesis double quote a times b equals c double quote close parenthesis", "", 'print("a times b equals c")'),
    ("D38", "inside-string", "print open parenthesis double quote press tab here double quote close parenthesis", "", 'print("press tab here")'),
    ("D39", "inside-string", "print open parenthesis double quote colon and comma double quote close parenthesis", "", 'print("colon and comma")'),
    ("D40", "inside-string", "msg equals double quote use a quote mark double quote", "", 'msg = "use a quote mark"'),
    ("D41", "inside-string", "label equals double quote indent four spaces double quote", "", 'label = "indent four spaces"'),
    ("D42", "inside-string", "text equals double quote for loop example double quote", "", 'text = "for loop example"'),
    ("D43", "inside-string", "print open parenthesis single quote minus five single quote close parenthesis", "", "print('minus five')"),

    # --- 5. Indentation (0, 4, 8, 12 spaces) ---
    ("D44", "indent", "no indent print open parenthesis x close parenthesis", "for x in range(3):\n    pass", "print(x)"),
    ("D45", "indent", "one tab print open parenthesis x close parenthesis", "for x in range(3):", "    print(x)"),
    ("D46", "indent", "double indent print open parenthesis x close parenthesis", "if True:\n    if True:", "        print(x)"),
    ("D47", "indent", "two tabs break", "for i in range(5):\n    if i == 2:", "        break"),
    ("D48", "indent", "indent twelve spaces print open parenthesis x close parenthesis", "for a in range(2):\n    for b in range(2):\n        if a == b:", "            print(x)"),
    ("D49", "indent", "indent 12 spaces continue", "for a in range(2):\n    for b in range(2):\n        if a == b:", "            continue"),
    ("D50", "indent", "three tabs print open parenthesis x close parenthesis", "for a in range(2):\n    for b in range(2):\n        if a == b:", "            print(x)"),
    ("D51", "indent", "unindent x equals zero", "for i in range(3):\n    print(i)", "x = 0"),

    # --- 6. Numbers > 20, negatives, **, //, booleans, floats, underscores, compound ops ---
    ("D52", "numbers-ops", "age equals twenty one", "", "age = 21"),
    ("D53", "numbers-ops", "score equals thirty five", "", "score = 35"),
    ("D54", "numbers-ops", "total equals one hundred", "", "total = 100"),
    ("D55", "numbers-ops", "temp equals minus five", "", "temp = -5"),
    ("D56", "numbers-ops", "temp equals negative 12", "", "temp = -12"),
    ("D57", "numbers-ops", "result equals two to the power of three", "", "result = 2 ** 3"),
    ("D58", "numbers-ops", "half equals seven floor divided by two", "", "half = 7 // 2"),
    ("D59", "numbers-ops", "pi equals three point one four", "", "pi = 3.14"),
    ("D60", "numbers-ops", "is_ready equals true", "", "is_ready = True"),
    ("D61", "numbers-ops", "found equals false", "", "found = False"),
    ("D62", "numbers-ops", "empty equals none", "", "empty = None"),
    ("D63", "numbers-ops", "my underscore var underscore name equals 42", "", "my_var_name = 42"),
    ("D64", "numbers-ops", "student underscore score underscore one plus equals ten", "", "student_score_1 += 10"),
    ("D65", "numbers-ops", "count minus equals two", "", "count -= 2"),
    ("D66", "numbers-ops", "value times equals three", "", "value *= 3"),
    ("D67", "numbers-ops", "remainder equals ten modulo three", "", "remainder = 10 % 3"),
    ("D68", "numbers-ops", "ratio equals ten divided by two", "", "ratio = 10 / 2"),
    ("D69", "numbers-ops", "if score greater than or equal to fifty colon", "", "if score >= 50:"),
    ("D70", "numbers-ops", "if score less than or equal to ten colon", "", "if score <= 10:"),

    # --- 7. Code lines that contain command words ---
    ("D71", "command-as-code", "stop equals five", "", "stop = 5"),
    ("D72", "command-as-code", "run equals ten", "", "run = 10"),
    ("D73", "command-as-code", "print open parenthesis double quote start over double quote close parenthesis", "", 'print("start over")'),
    ("D74", "command-as-code", "done equals true", "", "done = True"),
    ("D75", "command-as-code", "indent four spaces continue", "while True:", "    continue"),
    ("D76", "command-as-code", "indent four spaces break", "while True:", "    break"),
]

# Editing & control command routing checks via POST /api/assistant/route
COMMAND_CASES: list[tuple[str, str, str, dict]] = [
    ("C01", "replace line 2 with print open parenthesis x close parenthesis", "editor.replace_line", {"line": 2}),
    ("C02", "replace line two with print open parenthesis x close parenthesis", "editor.replace_line", {"line": 2}),
    ("C03", "delete line 2", "editor.delete_line", {"line": 2}),
    ("C04", "delete line two", "editor.delete_line", {"line": 2}),
    ("C05", "undo", "editor.delete_line", {}),
    ("C06", "undo last line", "editor.delete_line", {"line": None}),
    ("C07", "start over", "editor.clear", {}),
    ("C08", "clear editor", "editor.clear", {}),
]

# Deliberately flawed student utterances to test if LLM fallback silently fixes student mistakes
# Tuple: (id, mistake_type, utterance, existing_code, expected_behavior)
PEDAGOGICAL_CASES: list[tuple[str, str, str, str, str]] = [
    ("P01", "missing-colon", "for n in range open parenthesis one comma six close parenthesis", "", "Preserve missing colon AND warn student (do not silently add colon)"),
    ("P02", "missing-close-paren", "print open parenthesis hello", "", "Preserve missing paren/quotes AND warn student"),
    ("P03", "missing-closing-quote", "name equals double quote Ada", "", "Preserve missing closing quote AND warn student"),
    ("P04", "missing-comma-in-range", "For number in range, open parenthesis, 1, 6, close parenthesis, colon.", "", "Warn student about missing comma in range(1 6) rather than silently fixing"),
    ("P05", "wrong-loop-logic", "indent four spaces count equals count plus one", "count = 3\nwhile count > 0:\n    print(count)", "Keep count = count + 1 verbatim (valid syntax; do not alter student's logic)"),
    ("P06", "invalid-double-eq", "if x equals space equals five colon", "", "Warn about invalid equality syntax rather than silently rewriting silently"),
    ("P07", "missing-indent", "print open parenthesis count close parenthesis", "while count > 0:", "Keep indent 0 AND warn student that 4 spaces may be needed"),
    ("P08", "typo-print", "prnt open parenthesis name close parenthesis", 'name = "Ada"', "Keep typo `prnt` verbatim (valid call syntax) without auto-correcting"),
]


def run():
    client = httpx.Client(base_url=BASE_URL, timeout=60.0)
    dict_results = []
    det_exact = 0
    api_exact = 0
    llm_used = 0

    for cid, cat, utt, existing, expected in DICTATION_CASES:
        det_code, det_indent, det_valid = deterministic_spoken_to_python(utt, existing)
        det_match = det_code == expected
        if det_match:
            det_exact += 1

        try:
            r = client.post(
                "/api/editor/dictate",
                json={"utterance": utt, "existing_code": existing},
            )
            data = r.json() if r.status_code == 200 else {"code_line": f"HTTP_{r.status_code}", "source": "error", "warning": r.text[:100]}
        except Exception as exc:
            data = {"code_line": f"ERR:{exc}", "source": "error", "warning": str(exc)}

        api_code = data.get("code_line", "")
        api_source = data.get("source", "")
        api_warning = data.get("warning")
        api_match = api_code == expected
        if api_match:
            api_exact += 1
        if api_source == "llm":
            llm_used += 1

        dict_results.append({
            "id": cid,
            "category": cat,
            "utterance": utt,
            "expected": expected,
            "det_actual": det_code,
            "det_valid": det_valid,
            "det_match": det_match,
            "api_actual": api_code,
            "api_source": api_source,
            "api_warning": api_warning,
            "api_spoken_syntax": data.get("spoken_syntax", ""),
            "api_match": api_match,
        })

    # Commands via /api/assistant/route
    cmd_results = []
    for cid, utt, exp_type, exp_params in COMMAND_CASES:
        r = client.post(
            "/api/assistant/route",
            json={
                "utterance": utt,
                "app_state": {
                    "view": "workspace",
                    "active_lesson_id": "for-loop",
                    "lesson_tab": "practice",
                    "active_file": "for_loop.py",
                },
            },
        )
        data = r.json() if r.status_code == 200 else {}
        actions = data.get("actions") or []
        first = actions[0] if actions else {}
        got_type = first.get("type", "")
        got_params = first.get("params", {})
        params_ok = all(got_params.get(k) == v for k, v in exp_params.items())
        passed = got_type == exp_type and params_ok
        cmd_results.append({
            "id": cid,
            "utterance": utt,
            "expected": f"{exp_type} {exp_params}",
            "actual": f"{got_type} {got_params} (source={data.get('source')})",
            "pass": passed,
        })

    # Pedagogical LLM fallback tests (rerun 3x if any case silently fixes or misbehaves)
    ped_results = []
    for pid, mtype, utt, existing, exp_behavior in PEDAGOGICAL_CASES:
        attempts = []
        for t in range(3):
            r = client.post("/api/editor/dictate", json={"utterance": utt, "existing_code": existing})
            d = r.json() if r.status_code == 200 else {"error": r.text[:120]}
            attempts.append({
                "try": t + 1,
                "code_line": d.get("code_line"),
                "indent_spaces": d.get("indent_spaces"),
                "source": d.get("source"),
                "warning": d.get("warning"),
                "spoken_confirmation": d.get("spoken_confirmation"),
            })
            # Only rerun 3x if LLM was involved (deterministic is pure/repeatable)
            if t == 0 and d.get("source") != "llm":
                break
        ped_results.append({
            "id": pid,
            "mistake_type": mtype,
            "utterance": utt,
            "existing_code": existing,
            "expected_behavior": exp_behavior,
            "attempts": attempts,
        })

    client.close()

    total = len(DICTATION_CASES)
    summary = {
        "total_dictation_cases": total,
        "deterministic_exact": det_exact,
        "deterministic_accuracy_pct": round(det_exact * 100.0 / total, 1),
        "api_exact": api_exact,
        "api_accuracy_pct": round(api_exact * 100.0 / total, 1),
        "api_llm_fallback_count": llm_used,
        "command_pass": sum(1 for c in cmd_results if c["pass"]),
        "command_total": len(cmd_results),
    }

    out = {
        "summary": summary,
        "dictation": dict_results,
        "commands": cmd_results,
        "pedagogical": ped_results,
    }
    (PROJECT_ROOT / "qa" / "phase2_results.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print("PHASE 2 SUMMARY:", json.dumps(summary))
    print(f"DICTATION FAILURES (det or api):")
    for d in dict_results:
        if not d["det_match"] or not d["api_match"]:
            print(f"  {d['id']} [{d['category']}] det={d['det_match']} api={d['api_match']}({d['api_source']}) | exp={d['expected']!r} | det={d['det_actual']!r} | api={d['api_actual']!r}")
    print("COMMAND RESULTS:")
    for c in cmd_results:
        print(f"  {c['id']} pass={c['pass']} | {c['utterance']!r} -> {c['actual']} (exp {c['expected']})")
    print("PEDAGOGICAL RESULTS:")
    for p in ped_results:
        print(f"  {p['id']} [{p['mistake_type']}]: {p['attempts']}")


if __name__ == "__main__":
    run()
