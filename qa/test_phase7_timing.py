"""Phase 7 QA: Interruptions, Race Conditions, and Timing Tests.

Uses Playwright Chrome with a fresh temporary profile (no permission relaxation)
and page.route delays to test in-flight requests cleanly against live backend.
"""

from __future__ import annotations

import json
import shutil
import tempfile
import uuid
from pathlib import Path

from playwright.sync_api import sync_playwright

PROJECT_ROOT = Path(__file__).resolve().parents[1]
APP_URL = "http://localhost:5173"
API_URL = "http://127.0.0.1:8000"

INSTRUMENT_JS = r"""
(() => {
  window.__t7 = {
    tts: [],
    synth: [],
    draft_saves: [],
  };
  if (window.speechSynthesis && window.speechSynthesis.speak) {
    const orig = window.speechSynthesis.speak.bind(window.speechSynthesis);
    window.speechSynthesis.speak = (u) => {
      window.__t7.synth.push({ t: Date.now(), text: u?.text || '' });
      return orig(u);
    };
  }
  const origFetch = window.fetch.bind(window);
  window.fetch = async (input, init = {}) => {
    const url = typeof input === 'string' ? input : (input?.url || '');
    const method = (init?.method || 'GET').toUpperCase();
    if (url.includes('/api/tts') && init?.body) {
      let txt = '';
      try { txt = JSON.parse(init.body).text || ''; } catch {}
      window.__t7.tts.push({ t: Date.now(), text: txt });
    }
    if (url.includes('/api/drafts') && method === 'POST' && init?.body) {
      try { window.__t7.draft_saves.push({ t: Date.now(), body: JSON.parse(init.body) }); } catch {}
    }
    return origFetch(input, init);
  };
})();
"""


def register_and_login(page, email, pw):
    page.goto(APP_URL, wait_until="networkidle")
    page.get_by_role("button", name="Create an account").click()
    page.fill("#full-name", "Timing QA")
    page.fill("#signup-email", email)
    page.fill("#signup-password", pw)
    page.get_by_role("button", name="Create account").click()
    page.wait_for_selector(".workspace", timeout=15000)
    page.wait_for_timeout(500)


def run():
    run_id = uuid.uuid4().hex[:6]
    email = f"qa_t7_{run_id}@example.test"
    pw = "TimingTest99!"
    results = []

    tmp_dir = tempfile.mkdtemp(prefix="bc_t7_")
    try:
        with sync_playwright() as p:
            ctx = p.chromium.launch_persistent_context(
                tmp_dir, channel="chrome", headless=True, viewport={"width": 1366, "height": 768}
            )
            ctx.add_init_script(INSTRUMENT_JS)
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.set_default_timeout(15000)

            register_and_login(page, email, pw)
            page.locator("button.module-lesson-btn:has-text('For Loop (with range)')").click()
            page.get_by_role("tab", name="Practice Task").click()
            page.wait_for_timeout(500)
            page.keyboard.press("Escape")
            page.wait_for_timeout(200)

            # T7.01: Escape while /api/assistant/route is in flight (delayed 1200ms)
            def delay_route(route):
                page.wait_for_timeout(1200)
                route.fulfill(
                    status=200,
                    content_type="application/json",
                    body=json.dumps({
                        "actions": [{"type": "lesson.open", "params": {"lesson_id": "while-loop"}}],
                        "spoken_response": "STALE_ROUTE_SPOKEN",
                        "source": "fast-path",
                    }),
                )

            page.route("**/api/assistant/route", delay_route)
            t0_tts = page.evaluate("() => window.__t7.tts.length + window.__t7.synth.length")
            page.fill("input.tutor-input-field", "open while loop")
            page.locator("button.tutor-send-btn").click()
            page.wait_for_timeout(250)
            page.keyboard.press("Escape")
            page.wait_for_timeout(1500)
            page.unroute("**/api/assistant/route", delay_route)
            h2_after = page.locator(".lesson-viewer-titles h2").inner_text()
            t1_tts = page.evaluate("() => [...window.__t7.tts, ...window.__t7.synth].map(x => x.text)")
            stale_spoke = any("STALE_ROUTE_SPOKEN" in t or "While Loop" in t for t in t1_tts[t0_tts:])
            results.append({
                "id": "T7.01-B+R",
                "what": "Escape cancels in-flight /api/assistant/route (VoiceAssistantContext.jsx:507)",
                "expected": "No navigation to While Loop and no spoken output after Escape",
                "actual": f"heading_after={h2_after!r}, spoken_after_esc={t1_tts[t0_tts:]}",
                "pass": ("While Loop" not in h2_after) and (not stale_spoke),
            })

            # Return to For Loop Practice
            page.locator("button.module-lesson-btn:has-text('For Loop (with range)')").click()
            page.get_by_role("tab", name="Practice Task").click()
            page.wait_for_timeout(400)
            page.keyboard.press("Escape")

            # T7.02: Switch lesson/file while /api/editor/dictate is in flight -> wrong file insertion check
            def delay_dictate(route):
                page.wait_for_timeout(1200)
                route.fulfill(
                    status=200,
                    content_type="application/json",
                    body=json.dumps({
                        "code_line": "x = 999  # STALE_DICTATION",
                        "indent_spaces": 0,
                        "spoken_syntax": "x equals 999",
                        "spoken_confirmation": "x equals 999",
                        "warning": None,
                        "source": "deterministic",
                    }),
                )

            page.route("**/api/editor/dictate", delay_dictate)
            # Trigger dictate_line through /api/assistant/route mock
            page.route("**/api/assistant/route", lambda r: r.fulfill(
                status=200, content_type="application/json",
                body=json.dumps({"actions": [{"type": "editor.dictate_line", "params": {"utterance": "x equals 999"}}], "spoken_response": "", "source": "fast-path"})
            ))
            page.fill("input.tutor-input-field", "dictate x equals 999")
            page.locator("button.tutor-send-btn").click()
            page.wait_for_timeout(200)
            # Switch to Variables lesson while dictate is still in flight!
            page.locator("button.module-toggle:has-text('Variables')").click()
            page.locator("button.module-lesson-btn:has-text('Variables in Python')").click()
            page.get_by_role("tab", name="Practice Task").click()
            page.wait_for_timeout(1600)
            vars_code = page.locator("textarea.code-input").input_value()
            page.unroute("**/api/editor/dictate")
            page.unroute("**/api/assistant/route")
            results.append({
                "id": "T7.02-B+R",
                "what": "Switch lesson/file during in-flight /api/editor/dictate (WorkspacePage.jsx:845)",
                "expected": "Dictated line is cancelled or inserted into original file (for_loop.py), NOT variables.py",
                "actual": f"variables.py content after delayed dictate resolved: {vars_code!r}",
                "pass": "STALE_DICTATION" not in vars_code,
            })

            # T7.03: Escape cancels in-flight /api/tutor/stream (AbortController check)
            page.keyboard.press("Escape")
            def delay_tutor(route):
                page.wait_for_timeout(1200)
                route.fulfill(
                    status=200,
                    content_type="application/x-ndjson",
                    body='{"type":"sentence","text":"STALE_TUTOR_SENTENCE."}\n{"type":"done","reply":"STALE_TUTOR_SENTENCE."}\n',
                )
            page.route("**/api/tutor/stream", delay_tutor)
            page.route("**/api/assistant/route", lambda r: r.fulfill(
                status=200, content_type="application/json",
                body=json.dumps({"actions": [{"type": "tutor.ask", "params": {"question": "hi"}}], "spoken_response": "", "source": "fast-path"})
            ))
            t0_n = page.evaluate("() => window.__t7.tts.length + window.__t7.synth.length")
            page.fill("input.tutor-input-field", "what is a loop")
            page.locator("button.tutor-send-btn").click()
            page.wait_for_timeout(250)
            page.keyboard.press("Escape")
            page.wait_for_timeout(1600)
            t1_texts = page.evaluate("() => [...window.__t7.tts, ...window.__t7.synth].map(x => x.text)")
            stale_tutor = any("STALE_TUTOR_SENTENCE" in t for t in t1_texts[t0_n:])
            page.unroute("**/api/tutor/stream")
            page.unroute("**/api/assistant/route")
            results.append({
                "id": "T7.03-B+R",
                "what": "Escape cancels in-flight /api/tutor/stream (WorkspacePage.jsx:516,1135)",
                "expected": "AbortController aborts stream; STALE_TUTOR_SENTENCE is never spoken",
                "actual": f"spoken_after_esc={t1_texts[t0_n:]}",
                "pass": not stale_tutor,
            })

            # T7.04: Edit file A and switch to file B within 250ms (< 700ms autosave debounce)
            page.locator("button.module-lesson-btn:has-text('For Loop (with range)')").click()
            page.get_by_role("tab", name="Practice Task").click()
            page.wait_for_timeout(600)
            saves_before = page.evaluate("() => window.__t7.draft_saves.length")
            ed = page.locator("textarea.code-input")
            ed.fill("print('FAST_SWITCH_EDIT_CHECK')")
            page.wait_for_timeout(200)  # < 700ms debounce!
            page.locator("button.module-lesson-btn:has-text('While Loop')").click()
            page.wait_for_timeout(1200)
            saves_after = page.evaluate("() => window.__t7.draft_saves")
            new_saves = saves_after[saves_before:]
            saved_for_loop = any("FAST_SWITCH_EDIT_CHECK" in json.dumps(s) for s in new_saves)
            results.append({
                "id": "T7.04-B+R",
                "what": "Edit file A then switch file within 200ms (< 700ms autosave debounce) (WorkspacePage.jsx:387)",
                "expected": "Pending edit to for_loop.py is flushed to POST /api/drafts on file switch",
                "actual": f"draft_saves_triggered={len(new_saves)}, contained_edit={saved_for_loop}, saves={new_saves}",
                "pass": saved_for_loop,
            })

            # T7.05: Sign out while /api/assistant/route is in flight
            def delay_signout_route(route):
                page.wait_for_timeout(1200)
                route.fulfill(
                    status=200,
                    content_type="application/json",
                    body=json.dumps({
                        "actions": [],
                        "spoken_response": "STALE_AFTER_SIGNOUT",
                        "source": "fast-path",
                    }),
                )
            page.route("**/api/assistant/route", delay_signout_route)
            s0 = page.evaluate("() => window.__t7.tts.length + window.__t7.synth.length")
            page.fill("input.tutor-input-field", "slow command before signout")
            page.locator("button.tutor-send-btn").click()
            page.wait_for_timeout(200)
            page.locator("button.avatar").click()
            page.wait_for_selector("#page-heading", timeout=10000)
            page.wait_for_timeout(1500)
            s1 = page.evaluate("() => [...window.__t7.tts, ...window.__t7.synth].map(x => x.text)")
            stale_so = any("STALE_AFTER_SIGNOUT" in t for t in s1[s0:])
            page.unroute("**/api/assistant/route")
            results.append({
                "id": "T7.05-B+R",
                "what": "Sign out while /api/assistant/route is in flight (VoiceAssistantContext.jsx:507, App.jsx:23)",
                "expected": "In-flight route is cancelled on sign-out; nothing speaks afterwards",
                "actual": f"spoken_after_signout={s1[s0:]}",
                "pass": not stale_so,
            })

            # T7.06: Two fast commands back-to-back
            register_and_login(page, f"qa_t7b_{run_id}@example.test", pw)
            page.locator("button.module-lesson-btn:has-text('For Loop (with range)')").click()
            page.wait_for_timeout(400)
            call_idx = {"n": 0}
            def stagger_routes(route):
                call_idx["n"] += 1
                n = call_idx["n"]
                if n == 1:
                    page.wait_for_timeout(900)
                    route.fulfill(status=200, content_type="application/json", body=json.dumps({"actions": [{"type": "lesson.open", "params": {"lesson_id": "while-loop"}}], "spoken_response": "FIRST_SLOW_CMD", "source": "fast-path"}))
                else:
                    page.wait_for_timeout(150)
                    route.fulfill(status=200, content_type="application/json", body=json.dumps({"actions": [{"type": "lesson.open", "params": {"lesson_id": "variables"}}], "spoken_response": "SECOND_FAST_CMD", "source": "fast-path"}))
            page.route("**/api/assistant/route", stagger_routes)
            page.fill("input.tutor-input-field", "first slow")
            page.locator("button.tutor-send-btn").click()
            page.wait_for_timeout(100)
            page.fill("input.tutor-input-field", "second fast")
            page.locator("button.tutor-send-btn").click()
            page.wait_for_timeout(1500)
            final_h2 = page.locator(".lesson-viewer-titles h2").inner_text()
            page.unroute("**/api/assistant/route")
            results.append({
                "id": "T7.06-B+R",
                "what": "Two fast commands back-to-back (older slower response arrives after newer faster one)",
                "expected": "Latest command ('variables') wins; older slower command ('while-loop') is discarded",
                "actual": f"final_heading={final_h2!r}",
                "pass": "Variables" in final_h2,
            })

            ctx.close()
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    # T7.07: Static verification of wake-word pause-during-speech & dropped inline command
    vac_src = (PROJECT_ROOT / "src" / "voice" / "VoiceAssistantContext.jsx").read_text(encoding="utf-8")
    pauses_when_speaking = 'assistantState === "speaking"' in vac_src
    drops_inline = "onInlineCommand: () => {" in vac_src
    results.append({
        "id": "T7.07-B",
        "what": "Wake-word listener pauses during speech & drops inline command (VoiceAssistantContext.jsx:898-914)",
        "expected": "Wake listener stays usable or preserves inline command spoken in same breath as 'Hey Vision'",
        "actual": f"pauses_during_speaking={pauses_when_speaking}, onInlineCommand_ignores_arg={drops_inline} (calls startWakeInterruptionCapture() with zero args)",
        "pass": (not pauses_when_speaking) and (not drops_inline),
    })

    # T7.08: Check Escape cancels in-flight /api/stt (no AbortController / captureCancelled check after fetch resolves)
    stt_section_idx = vac_src.find("/api/stt")
    stt_window = vac_src[max(0, stt_section_idx - 200): stt_section_idx + 1200] if stt_section_idx != -1 else ""
    stt_has_abort = "signal:" in stt_window or "AbortController" in stt_window
    stt_checks_cancel_after = "captureCancelledRef.current" in stt_window[stt_window.find("await fetch"):] if "await fetch" in stt_window else False
    results.append({
        "id": "T7.08-B+R",
        "what": "Escape cancels in-flight /api/stt fetch (VoiceAssistantContext.jsx:810-835)",
        "expected": "In-flight /api/stt uses AbortController or checks captureCancelledRef after await fetch before routing/speaking",
        "actual": f"stt_has_abort_signal={stt_has_abort}, checks_cancelled_after_fetch={stt_checks_cancel_after}",
        "pass": stt_has_abort or stt_checks_cancel_after,
    })

    # T7.09: Escape cancels in-flight /api/practice/introduce
    ws_src = (PROJECT_ROOT / "src" / "pages" / "WorkspacePage.jsx").read_text(encoding="utf-8")
    pi_has_abort = "practiceAbortRef.current" in ws_src and "signal: controller.signal" in ws_src
    dictate_idx = ws_src.find("/api/editor/dictate")
    dictate_window = ws_src[max(0, dictate_idx - 100): dictate_idx + 800] if dictate_idx != -1 else ""
    dictate_has_abort = "signal:" in dictate_window or "AbortController" in dictate_window
    results.append({
        "id": "T7.09-B+R",
        "what": "AbortController check on /api/practice/introduce & /api/editor/dictate (WorkspacePage.jsx:640,845)",
        "expected": "Both /api/practice/introduce and /api/editor/dictate pass AbortController signal cancelled by Escape/switch",
        "actual": f"practice_intro_has_abort={pi_has_abort}, dictate_has_abort={dictate_has_abort}",
        "pass": pi_has_abort and dictate_has_abort,
    })

    (PROJECT_ROOT / "qa" / "phase7_results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    passed = sum(1 for r in results if r["pass"])
    print(f"PHASE 7 DONE: {passed}/{len(results)} PASS")
    for r in results:
        print(f"  {'PASS' if r['pass'] else 'FAIL'} {r['id']}: {r['actual']}")


if __name__ == "__main__":
    run()
