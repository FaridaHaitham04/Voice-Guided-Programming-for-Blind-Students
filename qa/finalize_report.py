"""Assemble the final executive qa/REPORT.md with all 6 required sections intact."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "qa" / "REPORT.md"

body = REPORT.read_text(encoding="utf-8")
# Strip the temporary header from the top so our full deliverable header replaces it cleanly
idx = body.find("## Phase 0")
if idx != -1:
    body = body[idx:]

p2 = json.loads((ROOT / "qa" / "phase2_results.json").read_text(encoding="utf-8"))["summary"]
p3 = json.loads((ROOT / "qa" / "phase3_results.json").read_text(encoding="utf-8"))["summary"]
p6 = json.loads((ROOT / "qa" / "phase6_results.json").read_text(encoding="utf-8"))["summary"]
p8 = json.loads((ROOT / "qa" / "phase8_results.json").read_text(encoding="utf-8"))["summary"]

HEADER = f"""# BlindCode Full QA Report (ITCS-GP26-51)

- **Branch:** `Testing` (created from `main` at commit `7895563a9a1b70fe21840d5652faf86dfe61f6d4`)
- **Database used:** `BlindCodeDB_Test` on `.\\SQLEXPRESS01` (production `BlindCodeDB` untouched)
- **LLM runtime:** Ollama `qwen2.5-coder:1.5b` ran on **100% CPU** (`OLLAMA_NUM_GPU=0`, `1.2 GB`, `4096` context) across every LLM phase
- **Voice engines:** `faster-whisper base.en` (CPU/int8) & `Piper en_US-lessac-medium` (`length_scale=1.28`)
- **Browsers:** Google Chrome `159.0.8154.108` & Microsoft Edge `159.0.4402.78` (fresh temporary profiles, no relaxed autoplay/permissions except synthetic fake-mic in `T6.02`)
- **Application code changes made:** **None** (all QA artifacts are strictly under `qa/`)

---

## 1. Five-Line Verdicts — Can a Beginner Finish Lesson 1 Alone Today?

### Blind Student (`B` — keyboard & voice only, no screen reader)
1. **No — a blind beginner cannot finish Lesson 1 alone today.**
2. Sign-in and sign-up pages are completely silent (`0` spoken feedback), password typing leaks clear-text chars onto the screen while speaking nothing, and switching lessons or clicking `Run` produces **zero spoken output** (`aria-live` only).
3. Spoken code dictation drops to **67.1%** exact accuracy (and **0/9** inside quoted strings), while the LLM fallback silently fixes missing quotes/parens without warning and adds bogus 4-space indents (`3/3` runs).
4. Whisper misheard `"stop"` as `"Top."` and the router played audio instead (`3/3` runs), `Escape` fails to cancel in-flight `/api/assistant/route` and `/api/stt`, and the AI Tutor passed only **1/20** responses on manual Python/pedagogy review.
5. Lesson 1's audio/script also cite shifted line numbers (`line 2`/`3` vs `1`/`2`) and tell the student to edit starter code in an empty editor.

### Regular User (`R` — mouse, keyboard & screen)
1. **Partially — a sighted beginner can finish Lesson 1 by typing if they stay inside Lesson 1, but will hit serious friction.**
2. Opening all 7 lessons overflows the tab bar behind the AI Tutor sidebar at `1366×768`, completely hiding the **`Run` button** under the speed dropdown (`5R-03`, Chrome & Edge), and reloading the page logs them out (`5R-04`).
3. At `800×600` and `200%` zoom, `min-width: 1020px` clips the AI Tutor panel, audio restart icon, and editor area (`5R-09`, `5R-10`).
4. The code runner silently produces **wrong output on 17/60 programs** (e.g., `if`/`else` runs both branches, `1 == "1"` is true, missing colons/undefined names give no error), and `Check Answer` accepts **7/7** hardcoded wrong answers.
5. The AI Tutor hallucinates wrong Python fixes (`Q06`, `Q07`, `Q08`, `Q14`, `Q18`) and hands out full solutions when asked (`Q11`, `Q12`), while lesson scripts contradict the empty editor and `loop-control` contradicts itself (`break` vs `continue`).

---

## 2. Master Summary Table

| Test ID | Feature | Result (B) | Result (R) | Severity |
|---|---|---|---|---|
| `T0.01-B+R` | Git, versions, `ollama ps` & non-secret config | PASS | PASS | - |
| `T0.02-B+R` | `GET /api/health` (`BlindCodeDB_Test`) | PASS | PASS | - |
| `T0.03-B+R` | Baseline `pytest` (97/97) | PASS | PASS | - |
| `T0.04-B+R` | Baseline `npm run build` | PASS | PASS | - |
| `T1.01`–`T1.04`, `T1.06`–`T1.11`, `T1.13`–`T1.17`, `T1.19`–`T1.20`, `T1.23`, `T1.25`, `T1.32` | Core auth, token checks, welcome cap=4, cross-student isolation, lessons, streaming, 64B JWT key | PASS (20) | PASS (20) | - |
| `T1.05-B+R` | Register accepts invalid email format (`200`) | FAIL | FAIL | Medium |
| `T1.12-B+R` | Login accepts 100 KB password into Argon2 | FAIL | FAIL | Medium |
| `T1.18-B+R` | Drafts accepts 500 KB `code_content` (`200`) | FAIL | FAIL | Medium |
| `T1.21-B+R` | `/api/assistant/route` accepts 50 KB utterance (`200`) | FAIL | FAIL | Medium |
| `T1.22-B+R` | `/api/editor/dictate` 20 KB crashes `500 MemoryError` | FAIL | FAIL | Medium |
| `T1.24-B+R` | `/api/tutor` accepts empty `user_message=""` (`200`) | FAIL | FAIL | Low |
| `T1.26-B+R` | `/api/tutor/new-example` fails `2/3` (`502 inconsistent steps`) | FAIL | FAIL | Medium |
| `T1.27-B+R` | `/api/stt` corrupt WAV crashes `500 InvalidDataError` | FAIL | FAIL | Medium |
| `T1.28-B+R` | `/api/tts` 21 KB unauthenticated text DoS (`>15s` timeout) | FAIL | FAIL | Medium |
| `T1.29-B+R` | Simulated DB outage returns raw `500` on register/login | FAIL | FAIL | High |
| `T1.30-B+R` | Simulated Ollama outage: lazy stream breaks `503` & `fallback:true` | FAIL | FAIL | High |
| `T1.31-B+R` | 14/17 endpoints unauthenticated, no rate limiting | FAIL | FAIL | Medium |
| `T2.01-B+R` | Dictation accuracy: det **60.5%**, API **67.1%**, strings **0/9** | FAIL | FAIL | **Critical** |
| `T2.02-B+R` | Command routing (`undo`, `start over`, `C02` corrupted param) | FAIL | FAIL | High |
| `T2.03-B` | LLM dictation silently fixes mistakes (`3/3`) & bogus indent (`3/3`) | FAIL | N/A | High |
| `T3.01-B+R` | `runPython.js` vs CPython: **17 silent wrong**, **16 missing error** | FAIL | FAIL | **Critical** |
| `T3.02-B+R` | `Check Answer` accepted **7/7** hardcoded/wrong solutions | FAIL | FAIL | High |
| `T4.01-B+R` | Frontend/backend `lessonsData.json` parity | PASS | PASS | - |
| `T4.02` | 7 lessons script/audio/example/practice consistency | FAIL (0/7) | FAIL (0/7) | High |
| `5B-01` | Sign-in landing speaks nothing (`0 spoken`) | FAIL | N/A | **Critical** |
| `5B-02` | Password typing silent + visible clear-text DOM banner leak | FAIL | FAIL (privacy) | High |
| `5B-03`, `5B-05` | Auth & validation errors `aria-live` only (`0 spoken`) | FAIL | N/A | High |
| `5B-04` | Sign In -> Sign Up drops focus to `BODY` (`0 spoken`) | FAIL | N/A | High |
| `5B-06`, `5B-16` | Welcome lesson audio auto-played after submit gesture | PASS | N/A | - |
| `5B-07` | All 7 lessons reachable by keyboard, `0 spoken` on switch | FAIL | N/A | High |
| `5B-08`, `5B-09`, `5B-10`, `5B-13`, `5B-14` | Way 2 syntax, Escape silence, Practice intro, Check Answer, Space in input | PASS | N/A | - |
| `5B-11` | `Tab` trapped inside code editor (no escape hatch/hint) | FAIL | N/A | High |
| `5B-12` | `Run` button produces `0 spoken` output (`aria-live` only) | FAIL | N/A | **Critical** |
| `5B-15` | Sign out silent + Chrome leaked stale practice speech onto Sign In | FAIL | N/A | High |
| `5R-01`, `5R-02`, `5R-05`, `5R-06`, `5R-07`, `5R-08`, `5R-11` | Click lessons, audio player, draft restore, speed/outline, sign out, 1366px overflow, WCAG AA contrast | N/A | PASS | - |
| `5R-03` | Opening all 7 lessons hides `Run` button behind Tutor dropdown | N/A | FAIL | High |
| `5R-04` | Browser reload logs user out (JWT in React state only) | N/A | FAIL | Medium |
| `5R-09`, `5R-10` | Horizontal/vertical clipping at `800×600` and `200%` zoom | N/A | FAIL | Medium |
| `T6.01-B+R` | Piper->Whisper->Route/Dictate->Piper: cmds **9/10**, dict **6/10**, `V03` `"stop"`->`audio.play` (`3/3`) | FAIL | FAIL | **Critical** |
| `T6.02-B+R` | Browser synthetic fake-mic (`V01` PASS Chrome & Edge; 3 harness-limited) | PASS (V01) | PASS (V01) | - |
| `T6.03-B`, `T6.04-B` | Real microphone, Egyptian accent, Web Speech wake word | NOT VERIFIED | NOT VERIFIED | - |
| `T7.01-B+R` | `Escape` did not cancel in-flight `/api/assistant/route` | FAIL | FAIL | High |
| `T7.02-B+R` | `variables.py` not overwritten by delayed dictate mock | PASS | PASS | - |
| `T7.03-B+R` | `Escape` aborted in-flight `/api/tutor/stream` | PASS | PASS | - |
| `T7.04-B+R` | Edit + file switch within 200 ms lost unsaved draft | FAIL | FAIL | High |
| `T7.05-B+R` | Sign out during route spoke Sign In `tutor.ask` unexpectedly | FAIL | FAIL | High |
| `T7.06-B+R` | Slower first command overwrote faster second command | FAIL | FAIL | Medium |
| `T7.07-B` | Wake-word pauses during speech & drops inline command | FAIL | N/A | High |
| `T7.08-B+R` | `/api/stt` has no `AbortController` or post-fetch cancel check | FAIL | FAIL | High |
| `T7.09-B+R` | `/api/editor/dictate` has no `AbortController` | FAIL | FAIL | Medium |
| `T8.01` | Tutor quality (20 Qs): auto **6/20**, manual **1/20** | FAIL | FAIL | **Critical** |
| `T9.01-B+R` | Privacy audit (Web Speech cloud audio, password banner, unauth endpoints) | FAIL | FAIL | High |

---

## 3. Detailed Test Results (Phases 0–9)

"""

FOOTER = f"""
## 4. Consolidated Accuracy & Latency Tables

| Metric | Result | Notes |
|---|---|---|
| Phase 2 `deterministic_spoken_to_python` accuracy | **{p2['deterministic_exact']}/{p2['total_dictation_cases']} ({p2['deterministic_accuracy_pct']}%)** | Inside-strings: 0/9; 12-space/3-tab: 0/3 |
| Phase 2 live `POST /api/editor/dictate` (hybrid) accuracy | **{p2['api_exact']}/{p2['total_dictation_cases']} ({p2['api_accuracy_pct']}%)** | {p2['api_llm_fallback_count']} LLM fallbacks; LLM added bogus 4-space indents (`3/3`) |
| Phase 2 command routing (`POST /api/assistant/route`) | **{p2['command_pass']}/{p2['command_total']}** | `undo`->`audio.stop`, `start over`->`audio.replay`, `C02` corrupted utterance |
| Phase 3 `runPython.js` vs CPython 3.13 (60 programs) | **{p3['matches']}/60 MATCH** | **{p3['silent_wrong']} silent wrong**, **{p3['missing_error']} missing error**, **{p3['honest_unsupported']} honest unsupported** |
| Phase 3 `Check Answer` bypasses accepted | **{p3['bypass_accepted']}/{p3['bypass_total']}** | Hardcoded prints & wrong loop constructs accepted |
| Phase 6 Piper->Whisper command accuracy / avg WER | **{p6['commands_passed']} / {p6['avg_wer_commands']}** | `V03` `"stop"` -> `"Top."` -> `audio.play` (`3/3`) |
| Phase 6 Piper->Whisper dictation accuracy / avg WER | **{p6['dictation_passed']} / {p6['avg_wer_dictation']}** | Synthetic voice only (easier than Egyptian accents) |
| Phase 6 avg STT / TTS / round-trip latency | **{p6['avg_stt_ms']} ms / {p6['avg_tts_reply_ms']} ms / {p6['avg_roundtrip_ms']} ms** | CPU faster-whisper `base.en` + CPU Ollama + Piper |
| Phase 8 Tutor avg TTFS / total latency | **{p8['avg_ttfs_ms']} ms / {p8['avg_total_ms']} ms** | 100% CPU `qwen2.5-coder:1.5b` (6/20 auto, 1/20 manual) |

---

## 5. NOT VERIFIED Items & Manual Microphone Checklist (<30 Minutes)

### NOT VERIFIED (Automated Environment Limits)
- **`T6.03-B`:** Real human microphone recognition with room noise and Egyptian-accented English on commands & Python dictation.
- **`T6.04-B`:** Continuous Web Speech `"Hey, Vision"` wake-word detection, accuracy, barge-in interruption, and inline command behavior in real Chrome and Edge.
- **`T6.02` (`V05`, `V13`, `V19`):** Fake-mic WAV loop timed out before `MediaRecorder` stopped; needs real mic verification below.
- **Physical screen-reader testing (NVDA/JAWS/Narrator):** Out of scope for **B** (which explicitly tests blind users *without* a screen reader), but worth checking separately that `aria-live` doesn't double-speak with TTS.
- **GPU CUDA execution:** `backend/.env` currently sets `OLLAMA_NUM_GPU=0` (CPU mode); GPU kernel stability on RTX 3070 was not re-triggered to avoid modifying `.env`.

### Manual Checklist (<30 Min) — Split by View

**Blind Student (`B`, ~15 min — monitor off / eyes closed, no mouse, no screen reader):**
1. Open `http://localhost:5173` in Chrome (then repeat key steps in Edge). Can you tell what page you are on without looking?
2. Press `F2`, wait, say `"Hey, Vision"`. Does it chime/say `"I'm listening to you"`?
3. Say `"Hey, Vision, go to practice"` **in one breath**. Does it execute or drop the command?
4. Say `"Hey, Vision"` **while Vision or lesson audio is speaking**. Does it interrupt or ignore you?
5. With a real mic (and Egyptian-accented speaker), dictate Lesson 1 (`for number in range open parenthesis one comma six close parenthesis colon` and `indent four spaces print open parenthesis number close parenthesis`), plus say `"stop"`, `"undo"`, `"start over"`, `"replace line two with..."`. Record what Whisper hears and what Vision reads back.
6. Press `Run`, `Check Answer`, and `Escape` mid-sentence. Confirm whether you hear output and whether stale speech stops immediately.

**Regular User (`R`, ~10 min — screen on, real mic):**
1. Click `Enable "Hey, Vision"` and note whether Chrome/Edge shows the mic indicator and whether any privacy warning explains audio goes to Google/Microsoft servers.
2. Open 7 lessons and try clicking `Run` visually at 1366×768 and at 200% browser zoom (`Ctrl +`).
3. Speak 3 commands in a noisy room (`"pause recording"`, `"next lesson"`, `"read output"`) and verify visual pills (`Standby` / `Listening` / `Processing` / `Speaking`) match audio state.
4. Click `Stop (Esc)` mid-answer and verify speech stops and does not resume.
5. Refresh the page (`F5`) mid-lesson and confirm whether you are forced to sign in again.

---

## 6. Known Unfinished Work (Listed, Not Counted as New Bugs)

- `def`, `input()`, and real Python tracebacks are unsupported in `runPython.js`.
- Generated new examples (`/api/tutor/new-example`) are not spoken or inserted into the editor by the frontend.
- Lesson `assessments` cards are static placeholders.
- Curriculum currently covers only loops and variables (7 items total).
- *(Note: `else`/`elif` are unsupported, **but** executing both branches silently **is** counted as a Critical bug under `T3.01-B+R`.)*

---

## 7. Prioritized Proposed Fixes (NO Fixes Applied Yet — Waiting for Approval)

| Priority | Fix ID | Linked Test IDs | Files to Change & Approach | Risk |
|---|---|---|---|---|
| **P0** | `FIX-01` | `5B-01`, `5B-02`, `5B-03`, `5B-05`, `5B-07`, `5B-12`, `5B-15` | **`src/pages/SignInPage.jsx`, `SignUpPage.jsx`, `WorkspacePage.jsx`, `App.jsx`:** Call `speakText()` for auth errors, lesson switches, and `runCode()` output lines (not `aria-live` only); remove visible clear-text password banner (`SignInPage.jsx:57`); call `interruptAll()` on `signOut()`; move focus to heading/first input on auth view change. | Low |
| **P0** | `FIX-02` | `T2.01`, `T2.03`, `T6.01` (`V11`, `V16`) | **`backend/app/code_dictation.py`, `backend/app/prompts/code_dictation_system.md`:** Parse quoted string spans *before* indent/homophone/comma/symbol replacements; add 12 spaces / `three tabs` & `no indent`; expand numbers (`>20`, `negative`, floats), `**`, `//`, `True`/`False`/`None`; preserve syntax warnings even when LLM returns a repaired line; clamp LLM `indent_spaces` to `0` when no indent phrase & previous line doesn't end with `:`. | Medium |
| **P0** | `FIX-03` | `T3.01`, `T3.02` | **`src/utils/runPython.js`, `src/pages/WorkspacePage.jsx`:** Validate syntax via backend `ast.parse` (or strict JS checks) before running; explicitly reject unsupported constructs (`else`/`elif`, `and`/`or`/`not`, f-strings, `//`, undefined names, `range(...,0)`, div-by-zero) with clear spoken errors instead of wrong output; change `==`/`!=` to strict equality; add AST/construct checks to `Check Answer`. | Medium |
| **P0** | `FIX-04` | `T8.01`, `T1.26` | **`backend/app/prompts/tutor_system.md`, `backend/app/main.py`, `backend/app/tutor_context.py`:** Remove copyable `<example>` debug scenarios from `tutor_system.md`; supply `ast.parse` ground-truth error diagnostics to tutor context; upgrade LLM beyond 1.5B (once GPU/latency plan is set) or handle `read line N` deterministically; build `new-example` `code` from `"".join(step.code)` instead of rejecting 502. | Medium |
| **P1** | `FIX-05` | `T6.01` (`V03`), `T2.02` (`C02`, `C05`, `C07`) | **`backend/app/voice.py`, `backend/app/action_router.py`:** Prime Whisper with reflex command vocabulary; guard 1-word unclear transcripts from mapping to `audio.play`; normalize spoken line numbers (`one`..`twenty`) in fast-path; route `undo` -> `editor.delete_line` and `start over` -> `editor.clear` on practice tab; never let LLM rewrite `editor.replace_line` utterance params. | Low |
| **P1** | `FIX-06` | `T7.01`, `T7.04`, `T7.05`, `T7.06`, `T7.08`, `T7.09` | **`src/voice/VoiceAssistantContext.jsx`, `src/pages/WorkspacePage.jsx`:** Add `AbortController` + epoch counters to `/api/stt`, `/api/assistant/route`, and `/api/editor/dictate` (aborted in `interruptAll()` and `signOut()`); flush dirty draft autosave immediately before `openFile`/`selectLesson`. | Low |
| **P1** | `FIX-07` | `5R-03`, `5R-09`, `5R-10`, `5B-11` | **`src/pages/workspace.css`, `src/pages/WorkspacePage.jsx`:** Make `.tabs` scrollable (`overflow-x: auto; flex: 1; min-width: 0`) with pinned `Run` button + tab close (`×`) buttons; replace rigid `min-width: 1020px` with responsive breakpoints for `800×600` and `200%` zoom; add `Ctrl+M` / `Escape`+`Tab` escape hatch from code editor. | Low-Medium |
| **P1** | `FIX-08` | `T1.29`, `T1.30` | **`backend/app/main.py`:** Add FastAPI exception handler for `pyodbc.Error` returning HTTP 503 plain-English JSON; eagerly read the first chunk (`next(stream_iter)`) inside `try/except` in `/api/tutor/stream` and `/api/practice/introduce` so Ollama outages trigger HTTP 503 / deterministic fallback. | Low |
| **P1** | `FIX-09` | `T4.02` | **`src/data/lessonsData.json`, `backend/app/lessons_data.json`, `public/audio/lessons/*.wav`:** Align line numbers to `1..N`, align `loop-control` script/audio with `example.code` (or vice versa), remove references to pre-filled starter code, fix `getting-started` duration label (`1:19`), clarify `Space` limitation, and mention `Alt+D` dictation. Re-record changed WAVs. | Low-Medium |
| **P2** | `FIX-10` | `T1.05`, `T1.12`, `T1.18`, `T1.21`, `T1.22`, `T1.24`, `T1.27`, `T1.28`, `T1.31` | **`backend/app/main.py`, `code_dictation.py`, `action_router.py`:** Validate email format; enforce `max_length` on login password, draft content, route utterance, dictate utterance/code, tutor message, and TTS text; catch PyAV errors in `/api/stt` (return 400); add upload size cap & per-IP rate limiting before non-localhost deployment. | Low |
| **P2** | `FIX-11` | `T7.07`, `T9.01`, `5R-04` | **`src/voice/VoiceAssistantContext.jsx`, `src/voice/useWakeWord.js`, `src/App.jsx`:** Pass `inlineCommand` through to `processVoiceUtterance`; display a clear privacy disclosure before enabling cloud Web Speech wake word (noting local `Alt+V` option); prefer `localService === true` voices in `speechSynthesis` fallback; persist JWT in `sessionStorage` with expiry handling. | Low-Medium |
"""

REPORT.write_text(HEADER + body + FOOTER, encoding="utf-8")
print(f"Finalized qa/REPORT.md ({len(HEADER + body + FOOTER)} bytes)")
