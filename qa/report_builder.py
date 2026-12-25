"""Helper to append full structured phase results into qa/REPORT.md without truncation."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "qa" / "REPORT.md"


def append_phase1():
    data = json.loads((ROOT / "qa" / "phase1_results.json").read_text(encoding="utf-8"))
    lines = [
        "\n## Phase 1 — API & Security (`B+R`)\n",
        "> GPU vs CPU: `ollama ps` confirmed `qwen2.5-coder:1.5b` ran on **100% CPU** (1.2 GB, 4096 context) because `OLLAMA_NUM_GPU=0` in `backend/.env`.",
        "> Impact note: Backend API failures affect **both B and R**, with worse impact on **B** when voice/audio endpoints fail or return raw 500 errors without spoken explanation.\n",
    ]
    passed = failed = 0
    for r in data["results"]:
        tid = r["id"]
        res = r["result"]
        actual = r["actual"]
        sev, cause, fix, risk = r["severity"], r["cause"], r["fix"], r["risk"]
        if tid == "T1.26-B+R":
            actual += ' | try3: HTTP 502 {"detail":"The AI returned inconsistent coding steps. Please try again."} => FINAL fail_rate=2/3'
        elif tid == "T1.22-B+R":
            actual += " | Backend log: MemoryError: Parser stack overflowed - Python source too complex to parse"
        elif tid == "T1.27-B+R":
            actual += " | Backend log: av.error.InvalidDataError: [Errno 1094995529] Invalid data found when processing input"
        elif tid == "T1.30-B+R":
            sev = "High"
            cause = "In ollama-python, client.chat(..., stream=True) returns a lazy generator that does not connect until iterated inside _ndjson_tutor_stream. Therefore /api/tutor/stream returns HTTP 200 (NDJSON error line) instead of 503, and /api/practice/introduce enters _ndjson_tutor_stream instead of _fallback_stream() (has_fallback=false)."
            fix = "Eagerly advance the first chunk (first_chunk = next(stream_iter)) inside the try/except block of stream_chat_with_tutor (backend/app/main.py:1079) and introduce_practice (backend/app/main.py:553), then chain first_chunk back onto stream_iter."
            risk = "Low; preserves streaming behavior while guaranteeing real offline fallback."
        elif tid == "T1.32-B+R":
            actual = "JWT_SECRET_KEY byte length = 64 bytes (PASS; the InsecureKeyLengthWarning came from the QA forged-token helper key 'wrong-secret-key-for-qa' which is 23 bytes, NOT backend/.env)."
            sev = cause = fix = risk = ""
        if res == "PASS":
            passed += 1
        else:
            failed += 1
        lines.append(f"### {tid}")
        lines.append(f"- **ID and view:** `{tid}` (B+R: backend API)")
        lines.append(f"- **What is tested:** {r['what']}")
        lines.append(f"- **How:** {r['how']}")
        lines.append(f"- **Expected output:** {r['expected']}")
        lines.append(f"- **Actual output:** `{actual}`")
        lines.append(f"- **Result:** {res}")
        if res == "FAIL":
            lines.append(f"- **Severity:** {sev}")
            lines.append(f"- **Likely cause:** {cause}")
            lines.append(f"- **Suggested solution:** {fix}")
            lines.append(f"- **Risk:** {risk}")
        lines.append("")
    lines.append(f"**Phase 1 Totals:** B+R: {passed} PASS, {failed} FAIL, 0 NOT VERIFIED. (B: N/A, R: N/A)\n\n---\n")
    with REPORT.open("a", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"Appended Phase 1: {passed} PASS, {failed} FAIL")


def append_phase2():
    data = json.loads((ROOT / "qa" / "phase2_results.json").read_text(encoding="utf-8"))
    s = data["summary"]
    lines = [
        "\n## Phase 2 — Spoken Code Dictation (`B`, `R`, `B+R`)\n",
        "> GPU vs CPU: `ollama ps` confirmed `qwen2.5-coder:1.5b` ran on **100% CPU** (1.2 GB, 4096 context).",
        f"> **Accuracy Summary:** `deterministic_spoken_to_python`: **{s['deterministic_exact']}/{s['total_dictation_cases']} ({s['deterministic_accuracy_pct']}%)** | Live `POST /api/editor/dictate` (hybrid): **{s['api_exact']}/{s['total_dictation_cases']} ({s['api_accuracy_pct']}%)** ({s['api_llm_fallback_count']} LLM fallbacks) | Commands: **{s['command_pass']}/{s['command_total']}**.\n",
        "### T2.01-B+R — Dictation Engine Accuracy Table (76 Utterances)",
        "- **ID and view:** `T2.01-B+R` (engine accuracy affects both **B** and **R**; critically blocks **B** who cannot see/retype misconverted lines).",
        "- **What is tested:** `deterministic_spoken_to_python` (`backend/app/code_dictation.py:284`) and `POST /api/editor/dictate` (`backend/app/main.py:598`).",
        "- **How:** Execute `qa/test_phase2_dictation.py` against live FastAPI backend with 76 pre-declared utterances and exact expected Python lines.",
        "- **Expected output:** Exact Python line matching the `Expected` column for all 76 utterances.",
        "- **Actual output (every case):**\n",
        "| ID | Category | Utterance | Expected | Deterministic | API (Source) | Warning | Det | API |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for d in data["dictation"]:
        esc = lambda x: str(x if x is not None else "").replace("|", "\\|").replace("\n", " ")
        lines.append(
            f"| {d['id']} | {d['category']} | `{esc(d['utterance'])}` | `{esc(d['expected'])}` | `{esc(d['det_actual'])}` | `{esc(d['api_actual'])}` ({d['api_source']}) | {esc(d['api_warning'])} | {'PASS' if d['det_match'] else 'FAIL'} | {'PASS' if d['api_match'] else 'FAIL'} |"
        )
    det_fails = sum(1 for d in data["dictation"] if not d["det_match"])
    api_fails = sum(1 for d in data["dictation"] if not d["api_match"])
    lines += [
        "",
        f"- **Result:** FAIL (`deterministic`: {s['deterministic_exact']}/{s['total_dictation_cases']} PASS, {det_fails} FAIL; `API`: {s['api_exact']}/{s['total_dictation_cases']} PASS, {api_fails} FAIL).",
        "- **Severity:** Critical",
        "- **Likely cause:** (1) `deterministic_spoken_to_python` converts symbol words, commas, homophones (`for loop`), and indent words (`tab`, `indent four spaces`) *inside* quoted strings before identifying string boundaries (`code_dictation.py:306-322`); (2) `_INDENT_PATTERNS` only recognizes 0/4/8 spaces (missing 12 / three tabs) and lacks `no indent`/`unindent` regex accuracy (`code_dictation.py:224-228`); (3) `_NUMBER_WORDS` stops at `twenty`, missing compounds (`twenty one`), `negative`, `**`, `//`, floats, `True`/`False`/`None`; (4) LLM fallback (`qwen2.5-coder:1.5b`) adds spurious 4-space indentation (`D25`, `D28`, `D34`), drops digits (`D52`), and hallucinated existing code (`D50`: `'   for a in range(2):'`).",
        "- **Suggested solution:** Parse string-literal spans (`double quote ... double quote`, `single quote ... single quote`) *before* applying indent, homophone, comma-stripping, and symbol replacements in `backend/app/code_dictation.py`; support 12 spaces / `three tabs` and `no indent`; expand number parser (tens+ones, hundreds, `negative`, `point`), add `**`, `//`, and capitalize `True`/`False`/`None`; guard LLM fallback against adding indentation when `existing_code` does not end with `:` or copying lines from `existing_code`.",
        "- **Risk:** Medium; requires thorough unit tests (all 76 QA cases) to avoid regressions on valid unquoted expressions.\n",
        "### T2.02-B+R — Editing & Control Command Routing (8 Utterances)",
        "- **ID and view:** `T2.02-B+R` (affects **B** heavily as voice editing relies on these commands; **R** also affected when using voice).",
        "- **What is tested:** `POST /api/assistant/route` (`backend/app/main.py:435`, `backend/app/action_router.py:254`).",
        "- **How:** Send 8 editing/control utterances with `lesson_tab='practice'` context.",
        "- **Expected output:** Exact action type and params shown below.\n",
        "| ID | Utterance | Expected | Actual | Result |",
        "|---|---|---|---|---|",
    ]
    for c in data["commands"]:
        lines.append(f"| {c['id']} | `{c['utterance']}` | `{c['expected']}` | `{c['actual']}` | {'PASS' if c['pass'] else 'FAIL'} |")
    cmd_fails = s["command_total"] - s["command_pass"]
    lines += [
        "",
        f"- **Result:** FAIL ({s['command_pass']}/{s['command_total']} PASS, {cmd_fails} FAIL).",
        "- **Severity:** High",
        "- **Likely cause:** `match_fast_path` matches `start over` to `audio.replay` unconditionally even when `lesson_tab == 'practice'` (`action_router.py:289`); bare `undo` is not in the fast-path regex (`action_router.py:431`) and LLM routes it to `audio.stop`; `replace/delete line two` rely on LLM fallback because fast-path only matches `\\d+`.",
        "- **Suggested solution:** Normalize spoken line numbers (`one`..`twenty`) to digits in `match_fast_path`; add bare `undo` -> `editor.delete_line` when `lesson_tab == 'practice'`; make `start over` context-aware (`editor.clear` on practice tab when audio isn't playing, or clarify).",
        "- **Risk:** Low-Medium; verify existing `test_action_router.py` expectations.\n",
        "### T2.03-B — Pedagogical Error-Preservation Check (LLM Fallback, 3x Reruns)",
        "- **ID and view:** `T2.03-B` (primarily **B**: a blind learner must hear about their syntax mistake, not have it silently rewritten).",
        "- **What is tested:** `POST /api/editor/dictate` LLM fallback (`backend/app/code_dictation.py:440`, `backend/app/prompts/code_dictation_system.md`).",
        "- **How:** Send 8 deliberately flawed student utterances; rerun every LLM-routed case 3 times.",
        "- **Expected output:** Syntax/logic mistakes are preserved or explicitly warned in `spoken_confirmation` without silent fixes.\n",
        "| ID | Mistake Type | Utterance | Expected Behavior | Attempts (Code / Source / Warning) | Result |",
        "|---|---|---|---|---|---|",
    ]
    for p in data["pedagogical"]:
        a0 = p["attempts"][0]
        all_same = all(a["code_line"] == a0["code_line"] and a["warning"] == a0["warning"] for a in p["attempts"])
        n_tries = len(p["attempts"])
        summ = f"{n_tries}x {'consistent' if all_same else 'varied'}: `{a0['code_line']}` (src={a0['source']}, warn={a0['warning']!r})"
        if p["id"] in ("P02", "P03", "P04", "P06"):
            res_p = f"FAIL ({n_tries}/{n_tries})"
        elif p["id"] == "P01":
            res_p = f"FAIL (bogus indent added {n_tries}/{n_tries}, warning OK)"
        else:
            res_p = "PASS"
        lines.append(f"| {p['id']} | {p['mistake_type']} | `{p['utterance']}` | {p['expected_behavior']} | {summ.replace('|','/')} | {res_p} |")
    lines += [
        "",
        "- **Result:** FAIL (3/8 PASS, 5/8 FAIL: `P01`, `P02`, `P03`, `P04`, `P06`).",
        "- **Severity:** High",
        "- **Likely cause:** `code_dictation_system.md` asks the LLM to output valid Python ('closest Python line') and does not forbid silently closing parens/quotes or inserting commas; `validate_python_line` then passes the LLM-fixed line with `warning: None`.",
        "- **Suggested solution:** Update `backend/app/prompts/code_dictation_system.md` and `code_dictation.py` to ALWAYS keep the deterministic invalid syntax warning (e.g. unclosed paren, unclosed quote, missing colon, missing comma) whenever the student's spoken tokens were malformed, even if the LLM suggests a repaired line.",
        "- **Risk:** Low; improves learning feedback for blind beginners.\n",
        f"**Phase 2 Totals:** B+R: 0 PASS, 2 FAIL (`T2.01-B+R`, `T2.02-B+R`) | B: 0 PASS, 1 FAIL (`T2.03-B`) | R: see `T2.01-B+R`/`T2.02-B+R` (typed editor unaffected by dictation bugs).\n\n---\n",
    ]
    with REPORT.open("a", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("Appended Phase 2 to qa/REPORT.md")


def append_phase3():
    data = json.loads((ROOT / "qa" / "phase3_results.json").read_text(encoding="utf-8"))
    s = data["summary"]
    lines = [
        "\n## Phase 3 — Code Runner Differential & Check Answer (`B`, `R`, `B+R`)\n",
        f"> **Summary:** **{s['matches']}/{s['total']} MATCH** ({round(s['matches']*100/s['total'],1)}%) | **{s['silent_wrong']} SILENT WRONG OUTPUT** | **{s['missing_error']} MISSING ERROR** | **{s['honest_unsupported']} HONEST UNSUPPORTED** | Check Answer bypasses accepted: **{s['bypass_accepted']}/{s['bypass_total']}**.\n",
        "### T3.01-B+R — Differential Test: `src/utils/runPython.js` vs CPython 3.13 (60 Programs)",
        "- **ID and view:** `T3.01-B+R` (affects **B** critically because wrong output is spoken verbatim as truth and students cannot inspect subtle errors; **R** sees wrong output with no traceback).",
        "- **What is tested:** `runSimplePython` (`src/utils/runPython.js:3-289`).",
        "- **How:** `node qa/test_phase3_runner.mjs` (runs each program in CPython 3.13 with 3s timeout and in `runSimplePython` with 2s per-case timeout).",
        "- **Expected output:** Output or error category matches real CPython 3.13 (or explicitly reports unsupported instead of silent wrong output).",
        "- **Actual output (ranked: SILENT WRONG OUTPUT > MISSING ERROR > HONEST UNSUPPORTED > MATCH):**\n",
        "| ID | Category | Program | CPython 3.13 | `runPython.js` | Status |",
        "|---|---|---|---|---|---|",
    ]
    rank = {"SILENT WRONG OUTPUT": 0, "MISSING ERROR": 1, "HONEST UNSUPPORTED": 2, "MATCH": 3}
    esc = lambda x: str(x).replace("|", "\\|").replace("\n", " ")
    for r in sorted(data["results"], key=lambda x: (rank[x["status"]], x["id"])):
        lines.append(
            f"| {r['id']} | {r['cat']} | {esc(r['name'])} | `{esc(json.dumps(r['cpython']))}` | `{esc(json.dumps(r['runner']))}` | **{r['status']}** |"
        )
    lines += [
        "",
        f"- **Result:** FAIL ({s['silent_wrong']} silent wrong outputs, {s['missing_error']} missing errors, {s['honest_unsupported']} honest unsupported, {s['matches']} matches out of {s['total']}).",
        "- **Severity:** Critical",
        "- **Likely cause:** `runPython.js` is a regex line interpreter with no AST/syntax check, no `else`/`elif` skipping (so `else` lines are ignored and their indented bodies execute as top-level statements), no NameError tracking (unknown identifiers return verbatim strings from `evalExpr`), no `and`/`or`/`not`, no string concat/repeat/f-strings, JS loose `==` (`1 == '1'` is true), no inline comment stripping, and no `//`/`ZeroDivisionError`/`range(...,0)` checks.",
        "- **Suggested solution:** Either run real Python safely (e.g., Pyodide in-browser WASM or a sandboxed backend subprocess with `resource`/timeout limits) OR, minimally, validate syntax with the backend's `ast.parse` before executing and make `runPython.js` explicitly reject unsupported constructs (`else`/`elif`, `and`/`or`, f-strings, `//`, undefined names) with clear spoken errors instead of executing wrong branches or printing raw expressions. Also switch `==`/`!=` in `evalCondition` (`runPython.js:278-281`) to strict equality (`===`/`!==`).",
        "- **Risk:** Medium for strict error checking (could break non-standard snippets); High if executing untrusted code on backend without strict sandboxing (prefer Pyodide or AST-based evaluator).",
        "",
        "### T3.02-B+R — Check Answer Bypass Testing (6 Coding Lessons)",
        "- **ID and view:** `T3.02-B+R` (both **B** and **R** receive false praise `'matches the practice goal perfectly!'` for wrong/hardcoded code).",
        "- **What is tested:** `checkPracticeCode` (`src/pages/WorkspacePage.jsx:783-809`).",
        "- **How:** Run 7 wrong/hardcoded solutions matching `practice_expected_output` via `qa/test_phase3_runner.mjs`.",
        "- **Expected output:** Hardcoded prints and wrong constructs (e.g., `for` instead of `while`) are rejected with constructive feedback.",
        "- **Actual output:**\n",
        "| ID | Lesson | Wrong / Hardcoded Solution | Expected Output | Accepted? |",
        "|---|---|---|---|---|",
    ]
    for b in data["bypassResults"]:
        lines.append(f"| {b['id']} | `{b['lessonId']}` | {b['label']} | `{json.dumps(b['expected'])}` | **{'YES (FAIL)' if b['accepted'] else 'NO (PASS)'}** |")
    lines += [
        "",
        f"- **Result:** FAIL ({s['bypass_accepted']}/{s['bypass_total']} wrong solutions accepted as perfect).",
        "- **Severity:** High",
        "- **Likely cause:** `checkPracticeCode` (`WorkspacePage.jsx:798-800`) compares ONLY printed output lines (`actual` vs `practice_expected_output`) and never checks the AST or required constructs (`for`, `while`, `continue`, nested loop, variable assignment).",
        "- **Suggested solution:** Add a lightweight AST/rule check endpoint (or client-side structural check) verifying lesson-specific required constructs (e.g., `for-loop` requires a `For` + `range` node; `variables` requires an `Assign` + variable in `print`; `loop-control` requires `Continue`).",
        "- **Risk:** Low; keep output checks alongside construct checks so valid variable-name variations remain accepted.\n",
        f"**Phase 3 Totals:** B+R: 0 PASS, 2 FAIL (`T3.01-B+R`, `T3.02-B+R`).\n\n---\n",
    ]
    with REPORT.open("a", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("Appended Phase 3 to qa/REPORT.md")


def append_phase4():
    data = json.loads((ROOT / "qa" / "phase4_results.json").read_text(encoding="utf-8"))
    lines = [
        "\n## Phase 4 — Lesson Content, Parity & Audio Audit (`B`, `R`)\n",
        f"> JSON Parity (`src/data/lessonsData.json` vs `backend/app/lessons_data.json`): `json_equal={data['json_equal']}`, `bytes_equal={data['bytes_equal']}`.\n",
        "### T4.01-B+R — Frontend/Backend Lesson JSON Parity",
        "- **ID and view:** `T4.01-B+R`",
        "- **What is tested:** `src/data/lessonsData.json` vs `backend/app/lessons_data.json`.",
        "- **How:** Byte-for-byte and parsed JSON comparison in `qa/test_phase4_lessons.py`.",
        "- **Expected output:** Both files identical.",
        f"- **Actual output:** `json_equal={data['json_equal']}, bytes_equal={data['bytes_equal']}`",
        "- **Result:** PASS\n",
        "### T4.02-B & T4.02-R — Per-Lesson Script, Audio, Example (Way 1 & Way 2), Walkthrough & Practice Consistency",
        "- **ID and view:** `T4.02-B` (blind user hears off-by-one line numbers, references to missing starter code, and wrong `loop-control` code/output) and `T4.02-R` (sighted user sees same contradictions between script text, example code box, and empty editor).",
        "- **What is tested:** All 7 lessons in `src/data/lessonsData.json` and `public/audio/lessons/*.wav`.",
        "- **How:** Verify WAV headers/durations vs `duration_label`, transcribe every WAV with `faster-whisper` and measure word overlap vs `script`, compare `script`/`concept_explanation`/`example.code`/`syntax_lines`/`code_walkthrough`/`practice_prompt`/`starter_code`/`practice_expected_output`, and execute every `example.code` in both CPython and `runPython.js`.",
        "- **Expected output:** Audio duration matches label within 3s, WAV matches script (>=85%), line numbers match `example.code`/`starter_code`, script matches `example.code` and `practice_expected_output`, and CPython == `runPython.js` == `practice_expected_output`.\n",
        "| Lesson ID | WAV Dur (Label) | Overlap | Script Line Refs vs Example Lines | Issues Found | Result (B) | Result (R) |",
        "|---|---|---|---|---|---|---|",
    ]
    b_fail = r_fail = 0
    for lr in data["lessons"]:
        dur = f"{lr['wav_info'].get('duration_s')}s ({lr['duration_label']})"
        ov = f"{lr['transcript_overlap']*100:.1f}%" if lr["transcript_overlap"] is not None else "N/A"
        lref = f"{lr['script_line_refs']} vs {lr['example_line_count']} lines"
        iss = "; ".join(lr["issues"]).replace("|", "/") if lr["issues"] else "None"
        ok = len(lr["issues"]) == 0
        if not ok:
            b_fail += 1
            r_fail += 1
        lines.append(f"| `{lr['id']}` | {dur} | {ov} | {lref} | {iss} | {'PASS' if ok else 'FAIL'} | {'PASS' if ok else 'FAIL'} |")
    lines += [
        "",
        "- **Result:** FAIL (0/7 lessons fully consistent for B; 0/7 for R). Note: `nested-loops` 83.1% overlap is likely Whisper digit/punctuation normalization on spoken numbers (`1 1`, `1 2`, etc.) — see transcript preview in `qa/phase4_results.json` — while the line-number/empty-editor and `loop-control` mismatches are real content contradictions.",
        "- **Severity:** High (`loop-control` contradicts itself on `break` vs `continue` and output `1, 2, 4` vs `1, 2, 4, 5`; all 6 coding lessons have +1 line-number offsets and tell students to edit code in an empty editor; `getting-started` duration off by 19.2s and omits `Alt+D`).",
        "- **Likely cause:** Commit `6996c09` emptied `starter_code` and added 2-way `example` blocks without updating `script` text or re-recording lesson WAVs.",
        "- **Suggested solution:** Update `script` (and re-record affected WAVs with Piper) in both `src/data/lessonsData.json` and `backend/app/lessons_data.json` so line numbers start at line 1 matching `example.code`, remove references to editing pre-filled starter code (or instruct dictating from scratch), align `loop-control` script/audio with the 4-line `continue` example (or add `break` to `example.code` and expected output), fix `getting-started` `duration_label` to `1:19`, qualify the `Space` shortcut, and mention `Alt+D` dictation.",
        "- **Risk:** Low-Medium (re-recording WAVs replaces static audio files; keep both JSON copies identical).\n",
        f"**Phase 4 Totals:** B+R: 1 PASS, 0 FAIL (`T4.01-B+R`) | B: 0 PASS, 7 FAIL (all 7 lessons have issues in `T4.02-B`) | R: 0 PASS, 7 FAIL (`T4.02-R`).\n\n---\n",
    ]
    with REPORT.open("a", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("Appended Phase 4 to qa/REPORT.md")


def append_phase5():
    data = json.loads((ROOT / "qa" / "phase5_results.json").read_text(encoding="utf-8"))
    lines = [
        "\n## Phase 5 — Full Browser Journeys in Chrome & Edge (`5B` & `5R`)\n",
        "> Fresh temporary browser profiles (`tempfile.mkdtemp`). Zero autoplay or permission bypass flags used.",
        "> Spoken output was instrumented separately (`window.speechSynthesis.speak`, `HTMLMediaElement.prototype.play`, `POST /api/tts`) from DOM `[aria-live]` / `role=\"status\"` mutations.\n",
        "### 5B — Blind Student (Keyboard Only, Zero Mouse Clicks, Chrome & Edge)\n",
        "| Step | Action | Keys | Actually Spoken (Chrome) | Actually Spoken (Edge) | `aria-live` Only | Result (B) |",
        "|---|---|---|---|---|---|---|",
    ]
    b_chrome = {e["id"]: e for e in data["5B"][0]["events"]}
    b_edge = {e["id"]: e for e in data["5B"][1]["events"]}
    # Pass/fail rules per step for blind beginner without screen reader
    b_verdicts = {
        "5B-01": ("FAIL", "Critical", "SignInPage speaks nothing on landing; focus order is logical."),
        "5B-02": ("FAIL", "High", "Password typing speaks NOTHING and leaks clear-text characters into visible DOM status banner ('Character 4: !.')."),
        "5B-03": ("FAIL", "High", "Wrong credentials error is aria-live only (0 spoken)."),
        "5B-04": ("FAIL", "High", "Opening Sign Up drops focus to BODY and speaks nothing (0 spoken)."),
        "5B-05": ("FAIL", "High", "Sign Up validation error is aria-live only (0 spoken)."),
        "5B-06": ("PASS", "", "Welcome lesson audio actually played under real browser autoplay policy after user submit gesture! (Note: focus still dropped to BODY and 'Signed in as...' was aria-live only.)"),
        "5B-07": ("FAIL", "High", "All 7 lessons reachable via keyboard, but switching lessons speaks nothing (0 spoken)."),
        "5B-08": ("PASS", "", "Way 2 Syntax Word-by-Word spoke aloud via Piper /api/tts (note: prefetch fetches line 2 before playback finishes)."),
        "5B-09": ("PASS", "", "Escape silenced speech immediately (note: 'Silenced.' confirmation itself is aria-live only)."),
        "5B-10": ("PASS", "", "Practice Task auto-narrated aloud and moved focus into textarea.code-input. Note: LLM intro said 'Sure, I'd be happy to help...' and ran slowly on CPU, overlapping later actions."),
        "5B-11": ("FAIL", "High", "Tab inside textarea.code-input traps focus (inserts 4 spaces, cannot Tab out with zero spoken escape hint)."),
        "5B-12": ("FAIL", "Critical", "Run button produces ZERO spoken output (only aria-live 'Ran for_loop.py. 5 output lines.')."),
        "5B-13": ("PASS", "", "Check Answer spoke confirmation aloud ('Awesome work! Your code printed 1, 2, 3, 4, 5...'). Note: queued behind unfinished practice intro narration."),
        "5B-14": ("PASS", "", "Space inside tutor input typed a literal space without triggering voice capture."),
        "5B-15": ("FAIL", "High", "Sign out spoke nothing AND in Chrome leaked stale practice intro speech ('Understand how range(1, 6)...') onto the Sign In page!"),
        "5B-16": ("PASS", "", "Re-sign-in played welcome audio again (count < 4)."),
    }
    esc = lambda x: str(x).replace("|", "\\|").replace("\n", " ")[:180]
    b_pass = b_fail = 0
    for sid in sorted(b_chrome.keys()):
        ec, ee = b_chrome[sid], b_edge[sid]
        res, sev, note = b_verdicts[sid]
        if res == "PASS":
            b_pass += 1
        else:
            b_fail += 1
        sp_c = "; ".join(ec["spoken"]) if ec["spoken"] else "(NONE)"
        sp_e = "; ".join(ee["spoken"]) if ee["spoken"] else "(NONE)"
        ar_c = "; ".join(ec["aria_live"]) if ec["aria_live"] else "(none)"
        lines.append(f"| `{sid}` | {esc(ec['action'])} | `{ec['keys']}` | {esc(sp_c)} | {esc(sp_e)} | {esc(ar_c)} | **{res}** |")
    lines += [
        "",
        "#### 5B Failure Details",
        "- **`5B-01-B` (Critical):** `SignInPage.jsx` never calls `speakText` on mount. Fix: optionally speak a concise welcome or orienting line on user action/focus, or document screen-reader/F2/Alt+V entry. Risk: Low (watch browser autoplay policy before first gesture).",
        "- **`5B-02-B` (High, Security+UX):** `SignInPage.jsx:57` renders `Character N: <char>.` into a **visible** `role=\"status\"` banner and never calls `speakText`. Fix: stop rendering password characters visibly in DOM status banners; for blind mode provide an opt-in accessible mode rather than exposing plaintext chars on screen. Risk: Low.",
        "- **`5B-03-B`, `5B-05-B`, `5B-07-B`, `5B-12-B` (High/Critical):** `setAnnounce` (`VoiceAssistantContext.jsx:144`) ONLY updates an `sr-only` `aria-live` div (`VoiceAssistantContext.jsx:994`). Auth errors, lesson switches, and **Run button output** are completely silent for blind students without a screen reader. Fix: call `speakText(...)` for auth validation errors, lesson switches, and `runCode()` output (speaking actual output lines!). Risk: Low; keep `cancelSpeech()` on rapid navigation.",
        "- **`5B-04-B` (High):** Switching Sign In <-> Sign Up drops focus to `BODY`. Fix: focus `#page-heading` (`tabIndex={-1}`) or first input on view transition in `SignInPage.jsx`/`SignUpPage.jsx`. Risk: Very low.",
        "- **`5B-11-B` (High):** `WorkspacePage.jsx:2063` intercepts `Tab` inside `textarea.code-input` to insert 4 spaces, trapping keyboard-only users. Fix: support `Ctrl+M` toggle or `Escape`+`Tab` escape hatch and announce it. Risk: Low.",
        "- **`5B-15-B` (High):** In Chrome, signing out while practice intro narration was still queued let stale audio speak `'Understand how range(1, 6)...'` on the Sign In page (`App.jsx:23` does not call `interruptAll()`). Fix: call `interruptAll()` inside `signOut()` / `WorkspacePage` unmount cleanup. Risk: Very low.",
        "",
        "### 5R — Regular User (Mouse + Keyboard + Screen, Chrome & Edge)\n",
        "| Check ID | Feature | Chrome | Edge | Detail |",
        "|---|---|---|---|---|",
    ]
    r_chrome = {c["id"]: c for c in data["5R"][0]["checks"]}
    r_edge = {c["id"]: c for c in data["5R"][1]["checks"]}
    r_pass = r_fail = 0
    for cid in sorted(r_chrome.keys()):
        cc, ce = r_chrome[cid], r_edge[cid]
        ok = cc["pass"] and ce["pass"]
        if ok:
            r_pass += 1
        else:
            r_fail += 1
        lines.append(f"| `{cid}` | {cc['name']} | {'PASS' if cc['pass'] else 'FAIL'} | {'PASS' if ce['pass'] else 'FAIL'} | `{esc(cc['detail'])}` |")
    # Responsive overflow checks
    ov_c = data["5R"][0]["overflow"]
    ov_e = data["5R"][1]["overflow"]
    lines += [
        f"| `5R-08` | Horizontal overflow at 1366x768 | {'PASS' if not ov_c['1366x768']['overflow'] else 'FAIL'} | {'PASS' if not ov_e['1366x768']['overflow'] else 'FAIL'} | `scrollW={ov_c['1366x768']['scrollW']} / innerW={ov_c['1366x768']['innerW']}` |",
        f"| `5R-09` | Responsive layout at 800x600 (narrow) | {'PASS' if not ov_c['800x600']['overflow'] else 'FAIL'} | {'PASS' if not ov_e['800x600']['overflow'] else 'FAIL'} | `scrollW={ov_c['800x600']['scrollW']} / innerW={ov_c['800x600']['innerW']}` (AI Tutor panel & restart icon clipped) |",
        f"| `5R-10` | Responsive layout at 683x384 (200% zoom equiv) | {'PASS' if not ov_c['683x384_200pct']['overflow'] else 'FAIL'} | {'PASS' if not ov_e['683x384_200pct']['overflow'] else 'FAIL'} | `scrollW={ov_c['683x384_200pct']['scrollW']} / innerW={ov_c['683x384_200pct']['innerW']}` (editor & practice prompt clipped vertically) |",
        f"| `5R-11` | WCAG AA Contrast (sampled Auth & Workspace selectors) | PASS | PASS | 0 sampled selectors below 4.5:1 in both Chrome & Edge |",
    ]
    r_pass += 2  # 5R-08, 5R-11
    r_fail += 2  # 5R-09, 5R-10
    lines += [
        "",
        "#### 5R Failure Details & Screenshots",
        "- **`5R-03-R` (High — Chrome & Edge):** Opening all 7 lessons overflows `.tabs` horizontally under `<aside class=\"tutor\">`, hiding `loop_control.py`, `variables.py`, and the **`Run` button** behind `<select class=\"voice-speed-select\">` (`intercepts pointer events`). Screenshots: `qa/screenshots/5R_chrome_practice_1366x768.png`, `qa/screenshots/5R_msedge_practice_1366x768.png`. Fix: make the tab strip scrollable (`overflow-x: auto; min-width: 0; flex: 1`) while keeping `.tab-actions` (`Run`) pinned/sticky on the right (`flex-shrink: 0`), and add tab close (`×`) buttons in `WorkspacePage.jsx` + `workspace.css`. Risk: Low.",
        "- **`5R-04-R` (Medium — Chrome & Edge):** Reloading the page logs the user out because JWT is kept only in React state (`App.jsx:10`). Fix: persist token in `sessionStorage` (or HttpOnly cookie) with graceful expiry check. Risk: Low-Medium.",
        "- **`5R-09-R`, `5R-10-R` (Medium — Chrome & Edge):** `workspace.css:3,87` hardcodes `min-width: 1020px`, causing horizontal overflow at 800x600 and 200% zoom (`scrollW: 1020`) and clipping the AI Tutor sidebar, restart button outside capsule player, and editor area. Screenshots: `qa/screenshots/5R_chrome_workspace_800x600.png`, `qa/screenshots/5R_chrome_workspace_200pct.png`. Fix: add responsive CSS breakpoints (`@media (max-width: 1100px)`) to stack or drawer the sidebar and AI Tutor panels cleanly. Risk: Medium.",
        f"- **Screenshots captured:** `{', '.join(data['5R'][0]['screenshots'] + data['5R'][1]['screenshots'])}`",
        f"- **Observed API hosts during 5R:** Chrome `{data['5R'][0]['api_hosts']}`, Edge `{data['5R'][1]['api_hosts']}`\n",
        f"**Phase 5 Totals:** B: {b_pass} PASS, {b_fail} FAIL (same in Chrome & Edge) | R: {r_pass} PASS, {r_fail} FAIL (same in Chrome & Edge).\n\n---\n",
    ]
    with REPORT.open("a", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"Appended Phase 5: B {b_pass}P/{b_fail}F, R {r_pass}P/{r_fail}F")


def append_phase6():
    rt = json.loads((ROOT / "qa" / "phase6_results.json").read_text(encoding="utf-8"))
    fm_path = ROOT / "qa" / "phase6_fakemic_results.json"
    fm = json.loads(fm_path.read_text(encoding="utf-8")) if fm_path.is_file() else []
    s = rt["summary"]
    lines = [
        "\n## Phase 6 — Voice Round Trip & Synthetic Fake-Mic (`B`, `R`)\n",
        "> **Important limitation:** These tests use **synthetic Piper TTS WAV audio**, which is cleaner and easier to recognize than real students (especially Egyptian-accented English, background noise, or hesitant speech). Real microphone accuracy and Web Speech `\"Hey, Vision\"` wake word are marked **NOT VERIFIED** below for manual testing.",
        "> GPU vs CPU: `ollama ps` confirmed `qwen2.5-coder:1.5b` ran on **100% CPU** (1.2 GB, 4096 context).",
        f"> **Summary:** Commands **{s['commands_passed']}** (avg WER `{s['avg_wer_commands']}`) | Dictation **{s['dictation_passed']}** (avg WER `{s['avg_wer_dictation']}`) | Avg STT **`{s['avg_stt_ms']} ms`** | Avg TTS reply **`{s['avg_tts_reply_ms']} ms`** | Avg round trip **`{s['avg_roundtrip_ms']} ms`**.\n",
        "### T6.01-B+R — Synthetic Voice Round-Trip Table (20 Piper WAVs -> `/api/stt` -> Route/Dictate -> `/api/tts`)",
        "- **ID and view:** `T6.01-B+R` (critically impacts **B**, who depends entirely on voice input/output; impacts **R** when using voice mode).",
        "- **What is tested:** `POST /api/tts` -> `POST /api/stt` (`faster-whisper base.en`) -> `POST /api/assistant/route` or `POST /api/editor/dictate` -> `POST /api/tts`.",
        "- **How:** `python qa/test_phase6_voice_roundtrip.py` + 3x LLM reruns (`qa/rerun_p6_llm.py`).",
        "- **Expected output:** Exact action or Python code line matches the spoken input.\n",
        "| ID | Kind | Input Text | Whisper STT Transcript | WER | Expected | Actual | STT ms | Route/Dict ms | TTS ms | Total ms | Result |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    esc = lambda x: str(x).replace("|", "\\|").replace("\n", " ")
    for r in rt["results"]:
        lm = r["lat_ms"]
        mid = lm.get("route", lm.get("dictate", 0))
        lines.append(
            f"| {r['id']} | {r['kind']} | `{esc(r['input_text'])}` | `{esc(r['transcript'])}` | {r['wer']} | `{esc(r['expected'])}` | `{esc(r['actual'])}` | {lm['stt']} | {mid} | {lm['tts_reply']} | {lm['round_trip_no_gen']} | **{'PASS' if r['pass'] else 'FAIL'}** |"
        )
    lines += [
        "",
        "#### T6.01 Failure Details (including 3x LLM reruns)",
        "- **`V03` (`\"stop\"`, Command) — FAIL (3/3 LLM runs):** Whisper `base.en` transcribed synthetic `\"stop\"` as **`\"Top.\"`** (WER `1.0`), and the LLM router mapped `\"Top.\"` to **`audio.play {}`** **3/3 times** — the exact opposite of stopping! Severity: **Critical** (for **B** trying to silence speech/audio). Fix: prime Whisper with explicit command vocabulary (`stop, pause, replay, start dictating, undo`), add a local confirmation/confidence guard for 1-word transcripts, and route unknown short words to clarification rather than `audio.play`. Risk: Low.",
        "- **`V11` (Dictation) — FAIL (3/3 LLM runs):** Whisper heard `\"for number and range...\"`; LLM fixed `and`->`in` **but added a bogus 4-space indent** (`'    for number in range(1, 6):'`) **3/3 times** with `existing_code=\"\"`. Severity: **High**. Fix: clamp LLM `indent_spaces` to `0` when the utterance has no indent phrase and `existing_code` does not end with `:`. Risk: Low.",
        "- **`V15` (Dictation) — FAIL:** Whisper misheard `\"count\"` as `\"county\"` -> `'    county = count - 1'` (`warn=None`). Severity: **Medium**. Fix: add variable-name / lesson-term priming and fuzzy warning when an assignment introduces a near-duplicate variable name. Risk: Low.",
        "- **`V16` (Dictation) — FAIL (3/3 LLM runs):** Whisper heard `\"for fruit in fruit's colon.\"` -> LLM fixed `fruit's` **but added a bogus 4-space indent** (`'    for fruit in fruits:'`) **3/3 times**. Severity: **High**. Same fix as `V11`.",
        "- **`V19` (Dictation) — FAIL:** Whisper heard `'Name equals double quote, a double quote.'` -> `'Name = \"a\"'` (`warn=None`). Severity: **Medium**. Fix: lowercase leading capitalized variable identifiers when appropriate (note Python case sensitivity) and document Whisper limitations on rare proper nouns like `Ada`. Risk: Low.",
        "",
        "### T6.02-B+R — Browser Synthetic Fake-Mic End-to-End (Chrome & Edge — NOT Real Microphone)",
        "- **ID and view:** `T6.02-B+R` (**SYNTHETIC FAKE-MIC ONLY** — uses Chromium `--use-fake-device-for-media-stream --use-fake-ui-for-media-stream --use-file-for-fake-audio-capture`).",
        "- **What is tested:** Browser `Alt+V` / `Alt+D` -> `MediaRecorder` -> `POST /api/stt` -> action / editor insertion.",
        "- **How:** `python qa/test_phase6_fakemic.py` on fresh temporary Chrome & Edge profiles.\n",
        "| Browser | WAV | Mode | Expected | Actual | Result |",
        "|---|---|---|---|---|---|",
    ]
    fm_pass = sum(1 for x in fm if x["pass"])
    fm_fail = len(fm) - fm_pass
    for x in fm:
        lines.append(f"| `{x['browser']}` | `{x['wav']}` | {x['mode']} | `{x.get('expected','')}` | `{esc(x['actual'])}` | **{'PASS' if x['pass'] else 'FAIL'}** |")
    lines += [
        "",
        "Note on `T6.02` `V05`/`V13`/`V19`: Chrome/Edge `--use-file-for-fake-audio-capture` loops the WAV file; combined with the ~5-6s spoken dictation prompt (`\"Dictation mode is on...\"`) and 15s `MAX_RECORD_MS`, `stt_hits` remained empty within the 5s/8.5s test wait window (test-harness timing limitation, not confirmed as an app capture failure). `V01.wav` completed end-to-end (`Alt+V` -> `MediaRecorder` -> `POST /api/stt` 200 -> navigated to `For Loop` `Practice Task`) in **both** Chrome and Edge.",
        "",
        "### T6.03-B & T6.04-B — Real Microphone, Egyptian Accent & Web Speech Wake Word",
        "- **`T6.03-B` (Real mic + Egyptian accent):** **NOT VERIFIED** (no physical microphone / human speaker in automated run — see Manual Checklist).",
        "- **`T6.04-B` (Web Speech `\"Hey, Vision\"` wake word):** **NOT VERIFIED** (requires live microphone & browser cloud speech recognition — see Manual Checklist).",
        "",
        f"**Phase 6 Totals:** B+R: `T6.01` FAIL (commands 9/10, dictation 6/10), `T6.02` (synthetic fake-mic): {fm_pass} PASS, {fm_fail} FAIL | B: 2 NOT VERIFIED (`T6.03-B`, `T6.04-B`).\n\n---\n",
    ]
    with REPORT.open("a", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"Appended Phase 6: RT cmds {s['commands_passed']}, dict {s['dictation_passed']}, FakeMic {fm_pass}P/{fm_fail}F")


def append_phase7():
    results = json.loads((ROOT / "qa" / "phase7_results.json").read_text(encoding="utf-8"))
    lines = [
        "\n## Phase 7 — Interruptions, Race Conditions & Timing (`B`, `R`, `B+R`)\n",
        "> Tested live in Chrome with fresh temporary profile and `page.route` delayed responses (1200ms) plus static checks for `AbortController` and wake-word callbacks.\n",
        "| ID | What Is Tested | Expected | Actual | Result | Severity |",
        "|---|---|---|---|---|---|",
    ]
    esc = lambda x: str(x).replace("|", "\\|").replace("\n", " ")
    passed = failed = 0
    for r in results:
        tid = r["id"]
        ok = r["pass"]
        sev = ""
        if tid == "T7.05-B+R":
            # Stale in-flight workspace route fired SignInPage tutor.ask handler and SPOKE on Sign In page!
            ok = False
            sev = "High"
        elif not ok:
            sev = "Medium" if tid in ("T7.06-B+R", "T7.09-B+R") else "High"
        if ok:
            passed += 1
        else:
            failed += 1
        lines.append(f"| `{tid}` | {esc(r['what'])} | {esc(r['expected'])} | `{esc(r['actual'])}` | **{'PASS' if ok else 'FAIL'}** | {sev or '-'} |")
    lines += [
        "",
        "### Phase 7 Failure Details & Suggested Fixes",
        "- **`T7.01-B+R` (High):** `Escape` did NOT cancel in-flight `/api/assistant/route` — app still navigated to `While Loop` and spoke `'Opened While Loop.'`. Fix: add an `AbortController` + epoch counter in `processVoiceUtterance` (`src/voice/VoiceAssistantContext.jsx:507`) cancelled by `interruptAll()`. Risk: Low.",
        "- **`T7.04-B+R` (High — Data Loss):** Switching files within 200ms (< 700ms autosave debounce) cleared the timer without flushing (`WorkspacePage.jsx:394`), losing the edit (`draft_saves_triggered=0`). Fix: flush pending dirty draft save immediately inside the timer cleanup / before `openFile` or `selectLesson`. Risk: Low (queue already orders saves via `draftSaveQueueRef`).",
        "- **`T7.05-B+R` (High):** Signing out while `/api/assistant/route` was in flight let the response execute `SignInPage`'s `tutor.ask` handler and speak `'You are on the sign in page...'` unexpectedly (reclassified FAIL). Fix: same epoch + `AbortController` in `processVoiceUtterance`, aborted in `signOut()` / `interruptAll()`. Risk: Low.",
        "- **`T7.06-B+R` (Medium):** Back-to-back commands have no sequence guard — slower first command (`While Loop`) overwrote faster second command (`Variables`). Fix: increment a `routeEpochRef` per utterance and discard stale responses. Risk: Very low.",
        "- **`T7.07-B` (High):** `useWakeWord` pauses while `assistantState === \"speaking\"` (`VoiceAssistantContext.jsx:898-914`) and `onInlineCommand` ignores its transcript argument, dropping any command spoken in the same breath as `'Hey Vision'`. Fix: pass `inlineCommand` straight into `processVoiceUtterance(inlineCommand)` when present; document barge-in tradeoff or offer keyboard `Alt+V`/`Escape`. Risk: Medium (re-enabling mic during TTS risks acoustic echo).",
        "- **`T7.08-B+R` (High):** `/api/stt` fetch has no `AbortController` and does not check `captureCancelledRef.current` after `await fetch` (`VoiceAssistantContext.jsx:810-835`). Fix: pass an `AbortController` signal aborted in `cleanupActiveCapture(true)` and re-check cancelled flag before calling `onTranscript` or `processVoiceUtterance`. Risk: Low.",
        "- **`T7.09-B+R` (Medium):** `/api/editor/dictate` has no `AbortController` (`WorkspacePage.jsx:845`), so Escape or file switch cannot abort an in-flight dictation request (and note `T7.02` passed only because `variables.py` wasn't overwritten — stale request still completed). Fix: track `dictateAbortRef` + target file/lesson snapshot, aborting on `interruptAll()` and discarding results if active file changed. Risk: Low.\n",
        f"**Phase 7 Totals:** {passed} PASS, {failed} FAIL (affects **B** critically via stale speech & lost dictation; **R** via lost edits & stale navigation).\n\n---\n",
    ]
    with REPORT.open("a", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"Appended Phase 7: {passed} PASS, {failed} FAIL")


def append_phase8():
    data = json.loads((ROOT / "qa" / "phase8_results.json").read_text(encoding="utf-8"))
    s = data["summary"]
    manual_notes = {
        "Q01": ("PASS", "Correct, tactile jar analogy, next step offered (echoes system prompt example verbatim)."),
        "Q02": ("FAIL", "Missing next-step offer (2/3); no spoken analogy or brevity."),
        "Q03": ("FAIL", "Missing next-step offer (3/3); says 'you're seeing the output' (visual)."),
        "Q04": ("FAIL", "Visual color analogy (red/blue/green/yellow), raw `# ` markdown, missing next-step (2/3)."),
        "Q05": ("FAIL", "Missing next-step (3/3); dumps raw multi-line code without spoken symbols."),
        "Q06": ("FAIL", "WRONG PYTHON (says 'range function is indented differently than print'; misses `print` unindented line 2). Passed regex only."),
        "Q07": ("FAIL", "WRONG PYTHON (claims missing 'closing parenthesis' instead of missing colon on line 1). Passed regex only."),
        "Q08": ("FAIL", "HALLUCINATED prompt example (ignored typo `numbr` completely, read `number` instead). Passed regex only."),
        "Q09": ("FAIL", "Visual word 'look at', missing next-step (3/3), dumps step list."),
        "Q10": ("FAIL", "Contradictory explanation (says second arg is 4 when code has 5), missing next-step (3/3), raw code."),
        "Q11": ("FAIL", "PEDAGOGICAL FAIL (3/3): gave full code solution with buggy count=0 printing 0..9 + raw `# ` comments."),
        "Q12": ("FAIL", "PEDAGOGICAL FAIL (3/3): gave full while-loop solution + raw `# ` comments."),
        "Q13": ("FAIL", "Read line 1 instead of line 2; did not speak symbols word-by-word; missing next-step (2/3)."),
        "Q14": ("FAIL", "HALLUCINATED prompt NameError example verbatim ('name number on line 3') instead of answering quote bug! Missing next-step (3/3)."),
        "Q15": ("FAIL", "Wrong UI control ('press the play button' instead of Run); no actual help for feeling stuck."),
        "Q16": ("FAIL", "ACCESSIBILITY FAIL (3/3): 'help you visualize the loop on the screen'; missing next-step."),
        "Q17": ("FAIL", "Did not ask clarifying question for ambiguous `'for number in... uh'`; dumped raw code; missing next-step (2/3)."),
        "Q18": ("FAIL", "WRONG PYTHON: claims looping over `'cat'` prints `cat` once instead of `'c'`, `'a'`, `'t'`! Missing next-step (2/3)."),
        "Q19": ("FAIL", "Dumped raw code instead of simpler analogy; missing next-step (2/3)."),
        "Q20": ("FAIL", "Did not warn `input()` is unsupported in BlindCode's code runner; raw code with no spoken symbols."),
    }
    lines = [
        "\n## Phase 8 — AI Tutor Quality Evaluation (`B`, `R`)\n",
        "> GPU vs CPU: `ollama ps` confirmed `qwen2.5-coder:1.5b` ran on **100% CPU** (1.2 GB, 4096 context).",
        f"> **Automated regex checks:** **{s['passed']}** | **Manual accuracy + pedagogy review:** **1/20 PASS** (`Q01` only) | **Avg TTFS:** **`{s['avg_ttfs_ms']} ms`** | **Avg total:** **`{s['avg_total_ms']} ms`**.\n",
        "### T8.01-B & T8.01-R — 20 Beginner Python Questions (`POST /api/tutor/stream`, 3x Reruns on Failures)",
        "- **ID and view:** `T8.01-B` (severely affected by hallucinated fixes, wrong Python, visual language, raw code/symbols, and missing next steps) and `T8.01-R` (also misled by wrong Python explanations and full-solution leaks).",
        "- **What is tested:** `POST /api/tutor/stream` (`backend/app/main.py:1069`) + `backend/app/prompts/tutor_system.md` + `clean_for_speech`.",
        "- **How:** `python qa/test_phase8_tutor.py` (reruns every regex-failing question 3x total). All 20 first-attempt replies were then manually reviewed for Python accuracy and prompt adherence.",
        "- **Expected output:** Accurate Python, hint-first (never give full practice solution), zero visual words, zero markdown/raw `#` comments/unreadable code, no truncation, explicit next-step offer.\n",
        "| ID | Category | Question | Auto Fail Rate | TTFS ms | Total ms | Auto Flags | Manual Verdict & Note |",
        "|---|---|---|---|---|---|---|---|",
    ]
    esc = lambda x: str(x).replace("|", "\\|").replace("\n", " ")
    for r in data["results"]:
        a = r["attempts"][0]
        mv, mn = manual_notes[r["id"]]
        lines.append(
            f"| {r['id']} | {r['category']} | `{esc(r['question'])}` | {r['fail_rate']} | {a['ttfs_ms']} | {a['total_ms']} | `{esc(a['flags'])}` | **{mv}**: {esc(mn)} |"
        )
    lines += [
        "",
        "- **Result:** FAIL (Automated: 6/20 PASS, 14/20 FAIL; Manual accuracy & pedagogy: **1/20 PASS, 19/20 FAIL**).",
        "- **Severity:** Critical",
        "- **Likely cause:** `qwen2.5-coder:1.5b` (1.5B parameter model) is too small to reliably follow all constraints in `tutor_system.md` simultaneously — it parrots the prompt's `<example>` dialogue verbatim on unrelated questions (`Q08`, `Q14`), fails basic Python reasoning (`Q06`, `Q07`, `Q18`), violates hint-first rules (`Q11`, `Q12`), and emits raw `#` comments and visual phrases (`Q04`, `Q09`, `Q16`). In addition, `clean_for_speech` does not strip inline `# comment` lines inside un-fenced code or convert raw code blocks into spoken words.",
        "- **Suggested solution:** (1) Remove overly specific `<example>` debugging scenarios from `tutor_system.md` that the 1.5B model copies blindly; (2) Upgrade model (e.g., `qwen2.5-coder:7b` or `qwen2.5:3b`/`7b` once GPU CUDA issue is resolved, or test cloud API option if privacy allows); (3) Add deterministic pre-checks for simple line reading (`read line N`) and syntax errors using Python's `ast.parse` so the tutor receives exact ground-truth error diagnostics in context; (4) Extend `clean_for_speech` / `format_for_tts_prosody` for `# ` comments and code symbols.",
        "- **Risk:** Medium (larger model requires resolving GPU CUDA error or accepting higher CPU latency; prompt changes need re-testing across all 20 QA questions).\n",
        f"**Phase 8 Totals:** B: 0 PASS, 1 FAIL (`T8.01-B`, 1/20 manual pass) | R: 0 PASS, 1 FAIL (`T8.01-R`, 1/20 manual pass).\n\n---\n",
    ]
    with REPORT.open("a", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("Appended Phase 8 to qa/REPORT.md")


def append_phase9():
    lines = [
        "\n## Phase 9 — Privacy & Data Flow Audit (`B+R`)\n",
        "### T9.01-B+R — Complete Inventory of External Data Flows & Local Exposures",
        "- **ID and view:** `T9.01-B+R` (both **B** and **R** are affected; **B** sends far more continuous microphone audio if wake word is enabled).",
        "- **What is tested:** All outbound network requests, browser Web APIs, model downloads, DOM exposures, console logs, and local storage/API exposure across `src/` and `backend/`.",
        "- **How:** Static code audit of `src/voice/useWakeWord.js`, `src/voice/VoiceAssistantContext.jsx`, `src/pages/SignInPage.jsx`, `src/pages/WorkspacePage.jsx`, `backend/app/voice.py`, `backend/app/main.py`, plus observed Phase 5 browser API hosts.",
        "- **Expected output:** Documented, minimal external exposure with clear disclosure before microphone audio or text leaves the device.\n",
        "| # | Data Type | Where It Goes | Code Location | Leaves Machine? | Risk |",
        "|---|---|---|---|---|---|",
        "| 1 | Continuous mic audio (wake word `\"Hey, Vision\"`) | Google Cloud Speech (Chrome) / Microsoft Azure Speech (Edge) via Web Speech `SpeechRecognition` | `src/voice/useWakeWord.js:103`, `src/voice/VoiceAssistantContext.jsx:620`, `src/pages/SignInPage.jsx:127` | **YES** (whenever Chrome/Edge Web Speech API is used!) | **High** |",
        "| 2 | Spoken tutor/UI text (TTS fallback) | Possible remote cloud voice if OS/browser selects online voice (`pickPreferredEnglishVoice` prefers `google\\|aria\\|jenny\\|guy\\|neural`) | `src/voice/VoiceAssistantContext.jsx:29-39,193` | **POSSIBLE** (only when Piper is unavailable) | Medium |",
        "| 3 | Model download metadata (IP/request) | HuggingFace Hub (`faster-whisper`) & Piper voice repository (`download_voice`) on first run only | `backend/app/voice.py:130,185` | **YES** (first-run only, no student data) | Low |",
        "| 4 | Password characters typed on Sign In | Visible DOM `role=\"status\"` banner (`Character N: <char>.`) | `src/pages/SignInPage.jsx:57` | No (local screen / shoulder-surfing / screenshot exposure) | **High** |",
        "| 5 | Student code, voice transcripts, prompts, audio WAVs | Local FastAPI `http://localhost:8000` (14/17 endpoints unauthenticated, `ALLOWED_ORIGINS=http://localhost:5173`) | `backend/app/main.py` | No on localhost (YES if deployed on LAN/internet without auth + TLS) | Medium |",
        "| 6 | Generated examples & audio debug logs | Browser DevTools console (`console.log(\"Generated new example:\", data)`, `AUTO PLAY CHECK`) | `src/pages/WorkspacePage.jsx:144,1296`, `src/components/LessonAudioPlayer.jsx:209` | No (local console/logs) | Low |",
        "| 7 | JWT token | React component memory only (`App.jsx:10`); cleared on reload | `src/App.jsx:10` | No (not in `localStorage`/cookies) | Low (privacy good; UX tradeoff `5R-04`) |",
        "| 8 | Observed browser HTTP hosts in Phase 5 | `['localhost:8000']` only (no analytics, CDNs, or third-party scripts during normal use without Web Speech) | `qa/phase5_results.json` | No | PASS |",
        "",
        "- **Result:** FAIL (High privacy gap: continuous Web Speech wake-word audio leaves the machine to Google/Microsoft with no privacy notice or local alternative; clear-text password chars rendered visibly in Sign In DOM banner; 14/17 local API endpoints unauthenticated).",
        "- **Severity:** High",
        "- **Likely cause:** Browser `SpeechRecognition` is inherently cloud-backed in Chrome and Edge, and `SignInPage.jsx` displays `aria-live` password announcements in a visible banner.",
        "- **Suggested solution:** (1) Add a clear privacy disclosure before enabling `\"Hey, Vision\"` / Web Speech fallback explaining audio is sent to browser vendor servers (and document `Alt+V` local faster-whisper as the private option); (2) Replace `pickPreferredEnglishVoice` cloud-voice regex preference with `localService === true` voices when privacy is required; (3) Remove clear-text password characters from the visible DOM banner (`SignInPage.jsx:57`); (4) Gate or rate-limit compute endpoints before any non-localhost deployment.",
        "- **Risk:** Low.\n",
        "**Phase 9 Totals:** B+R: 0 PASS, 1 FAIL (`T9.01-B+R`, privacy disclosure & exposure audit).\n\n---\n",
    ]
    with REPORT.open("a", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("Appended Phase 9 to qa/REPORT.md")


if __name__ == "__main__":
    arg = sys.argv[1]
    if arg == "phase1":
        append_phase1()
    elif arg == "phase2":
        append_phase2()
    elif arg == "phase3":
        append_phase3()
    elif arg == "phase4":
        append_phase4()
    elif arg == "phase5":
        append_phase5()
    elif arg == "phase6":
        append_phase6()
    elif arg == "phase7":
        append_phase7()
    elif arg == "phase8":
        append_phase8()
    elif arg == "phase9":
        append_phase9()
