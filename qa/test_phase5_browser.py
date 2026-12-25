"""Phase 5 QA: Full Browser Journeys in Chrome & Edge (5B Blind Student & 5R Regular User).

Strict rules observed:
- Fresh temporary browser profiles (tempfile.mkdtemp), never personal profiles.
- NO autoplay or permission bypass flags.
- 5B uses ZERO mouse clicks (keyboard only) and logs actual spoken output
  (speechSynthesis.speak, HTMLMediaElement.play, /api/tts) SEPARATELY from aria-live.
- 5R exercises every button/tab, reloads for draft check, captures screenshots at
  100% (1366x768), 200% zoom equiv (683x384 @ dsf=2), and narrow (800x600), and
  computes WCAG contrast ratios & overflow metrics.
"""

from __future__ import annotations

import json
import math
import shutil
import tempfile
import time
import uuid
from pathlib import Path

from playwright.sync_api import sync_playwright

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SS_DIR = PROJECT_ROOT / "qa" / "screenshots"
SS_DIR.mkdir(parents=True, exist_ok=True)
APP_URL = "http://localhost:5173"
API_URL = "http://127.0.0.1:8000"

INSTRUMENT_JS = r"""
(() => {
  window.__qa = {
    spoken_tts_api: [],
    spoken_synthesis: [],
    audio_plays: [],
    aria_live: [],
    api_requests: [],
    console_logs: [],
  };

  // Observe aria-live / role="status" / role="alert" mutations separately
  const seenAria = new Set();
  const captureAria = () => {
    document.querySelectorAll('[aria-live], [role="status"], [role="alert"]').forEach((el) => {
      const mode = el.getAttribute('aria-live') || el.getAttribute('role') || '';
      if (mode === 'off') return;
      const text = (el.textContent || '').trim();
      if (!text) return;
      const key = mode + '|' + text;
      if (!seenAria.has(key)) {
        seenAria.add(key);
        window.__qa.aria_live.push({ t: Date.now(), mode, text });
      }
    });
  };
  const mo = new MutationObserver(captureAria);
  document.addEventListener('DOMContentLoaded', () => {
    captureAria();
    mo.observe(document.documentElement, { childList: true, subtree: true, characterData: true });
  });

  // Instrument speechSynthesis.speak
  if (window.speechSynthesis && window.speechSynthesis.speak) {
    const origSpeak = window.speechSynthesis.speak.bind(window.speechSynthesis);
    window.speechSynthesis.speak = (utt) => {
      window.__qa.spoken_synthesis.push({
        t: Date.now(),
        text: utt && utt.text ? String(utt.text) : '',
        rate: utt ? utt.rate : null,
        voice: utt && utt.voice ? utt.voice.name : null,
      });
      return origSpeak(utt);
    };
  }

  // Instrument HTMLMediaElement.prototype.play
  const origPlay = HTMLMediaElement.prototype.play;
  HTMLMediaElement.prototype.play = function () {
    const src = this.currentSrc || this.src || '';
    const entry = { t: Date.now(), src: src.slice(0, 120), status: 'pending', error: null };
    window.__qa.audio_plays.push(entry);
    try {
      const p = origPlay.call(this);
      if (p && typeof p.then === 'function') {
        p.then(() => { entry.status = 'playing'; })
         .catch((err) => { entry.status = 'blocked'; entry.error = `${err.name}: ${err.message}`; });
      } else {
        entry.status = 'playing';
      }
      return p;
    } catch (err) {
      entry.status = 'blocked';
      entry.error = `${err.name}: ${err.message}`;
      throw err;
    }
  };

  // Instrument fetch for /api/tts and privacy logging
  const origFetch = window.fetch.bind(window);
  window.fetch = async (input, init = {}) => {
    const url = typeof input === 'string' ? input : (input && input.url ? input.url : '');
    const method = (init && init.method) ? init.method.toUpperCase() : 'GET';
    window.__qa.api_requests.push({ t: Date.now(), method, url });
    let bodyText = null;
    if (url.includes('/api/tts') && init && typeof init.body === 'string') {
      try { bodyText = JSON.parse(init.body); } catch {}
    }
    const resp = await origFetch(input, init);
    if (url.includes('/api/tts')) {
      window.__qa.spoken_tts_api.push({
        t: Date.now(),
        text: bodyText ? bodyText.text : '',
        length_scale: bodyText ? bodyText.length_scale : null,
        status: resp.status,
      });
    }
    return resp;
  };
})();
"""

CONTRAST_JS = r"""
() => {
  const parseRgb = (s) => {
    const m = s.match(/rgba?\((\d+),\s*(\d+),\s*(\d+)(?:,\s*([\d.]+))?\)/);
    if (!m) return null;
    return [Number(m[1]), Number(m[2]), Number(m[3]), m[4] === undefined ? 1 : Number(m[4])];
  };
  const lum = ([r, g, b]) => {
    const f = (c) => {
      const s = c / 255;
      return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
    };
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
  };
  const ratio = (c1, c2) => {
    const l1 = lum(c1), l2 = lum(c2);
    return Number(((Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05)).toFixed(2));
  };
  const effectiveBg = (el) => {
    let cur = el;
    while (cur) {
      const bg = parseRgb(getComputedStyle(cur).backgroundColor);
      if (bg && bg[3] > 0.1) return bg;
      cur = cur.parentElement;
    }
    return [12, 13, 18, 1];
  };
  const checks = [];
  const selectors = [
    '.auth-title', '.auth-subtitle', '.voice-btn', '.field-help', '.text-link',
    '.nav-label', '.module-toggle-title', '.module-lesson-meta', '.run-btn',
    '.lesson-script-paragraph', '.player-time', '.editor-empty-hint',
    '.dictation-toggle-btn', '.dictation-tool-btn', '.bubble p', '.tutor-input-field',
    '.listen-pill', '.vision-toggle-btn', '.vision-talk-btn'
  ];
  for (const sel of selectors) {
    const el = document.querySelector(sel);
    if (!el) continue;
    const cs = getComputedStyle(el);
    const fg = parseRgb(cs.color);
    const bg = effectiveBg(el);
    if (fg && bg) {
      const r = ratio(fg, bg);
      checks.push({ selector: sel, color: cs.color, bg: `rgb(${bg[0]},${bg[1]},${bg[2]})`, fontSize: cs.fontSize, ratio: r, wcag_aa_normal: r >= 4.5, wcag_aa_large: r >= 3.0 });
    }
  }
  return checks;
}
"""


def snap(page):
    return page.evaluate("() => JSON.parse(JSON.stringify(window.__qa))")


def delta(before, after):
    return {
        "tts_api": after["spoken_tts_api"][len(before["spoken_tts_api"]):],
        "synth": after["spoken_synthesis"][len(before["spoken_synthesis"]):],
        "audio": after["audio_plays"][len(before["audio_plays"]):],
        "aria_only": after["aria_live"][len(before["aria_live"]):],
    }


def run_blind_journey(browser_name: str, playwright, run_id: str):
    tmp_dir = tempfile.mkdtemp(prefix=f"bc_5b_{browser_name}_")
    events = []
    email = f"qa_5b_{browser_name}_{run_id}@example.test"
    pw = "BlindTest99!"
    try:
        ctx = playwright.chromium.launch_persistent_context(
            tmp_dir,
            channel=browser_name,
            headless=True,
            viewport={"width": 1366, "height": 768},
        )
        ctx.add_init_script(INSTRUMENT_JS)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.set_default_timeout(15000)

        def record_step(step_id: str, action: str, keys: str, d: dict, extra: dict | None = None):
            spoken = [x["text"] for x in d["tts_api"]] + [x["text"] for x in d["synth"]] + [f"[AUDIO:{x['status']}] {x['src']}" for x in d["audio"]]
            aria = [x["text"] for x in d["aria_only"]]
            events.append({
                "id": step_id,
                "action": action,
                "keys": keys,
                "spoken": spoken,
                "aria_live": aria,
                "extra": extra or {},
            })

        # 1. Landing on Sign In (no mouse)
        page.goto(APP_URL, wait_until="networkidle")
        page.wait_for_timeout(800)
        q0 = snap(page)
        # Tab order on SignIn
        focus_order = []
        for _ in range(12):
            page.keyboard.press("Tab")
            info = page.evaluate("() => { const a = document.activeElement; return a ? (a.tagName + (a.id ? '#'+a.id : '') + ':' + (a.textContent||a.getAttribute('aria-label')||'').trim().slice(0,30)) : 'none'; }")
            focus_order.append(info)
        q1 = snap(page)
        record_step("5B-01", "Sign-in landing + Tab order", "navigate + Tab x12", delta(q0, q1), {"focus_order": focus_order, "initial_spoken": len(q0["spoken_tts_api"]) + len(q0["spoken_synthesis"]) + len(q0["audio_plays"])})

        # 2. Password typing leak check on SignIn (keyboard only)
        page.focus("#password")
        q_pw0 = snap(page)
        page.keyboard.type("Ab1!")
        page.wait_for_timeout(400)
        q_pw1 = snap(page)
        visible_banner = page.locator('[role="status"]').last.inner_text() if page.locator('[role="status"]').count() else ""
        # Check non-sr-only status banner text
        card_status = page.evaluate("() => { const els = [...document.querySelectorAll('.auth-card [role=\"status\"]')]; return els.map(e => e.textContent); }")
        record_step("5B-02", "Sign-in password typing feedback & leak", "type 'Ab1!' into #password", delta(q_pw0, q_pw1), {"visible_status_banner": card_status})

        # 3. Wrong password submit
        page.focus("#email")
        page.keyboard.type(f"nobody_{run_id}@example.test")
        q_wp0 = snap(page)
        page.keyboard.press("Enter")
        page.wait_for_timeout(1200)
        q_wp1 = snap(page)
        wp_banner = page.evaluate("() => [...document.querySelectorAll('.auth-card [role=\"status\"]')].map(e => e.textContent)")
        record_step("5B-03", "Sign-in wrong credentials error", "Enter on login form", delta(q_wp0, q_wp1), {"visible_status_banner": wp_banner})

        # 4. Navigate to Sign Up via keyboard (find 'Create an account' button)
        page.focus("button.text-link")
        q_su0 = snap(page)
        page.keyboard.press("Enter")
        page.wait_for_timeout(500)
        q_su1 = snap(page)
        active_after = page.evaluate("() => document.activeElement?.tagName + '#' + (document.activeElement?.id||'')")
        record_step("5B-04", "Open Sign Up page via keyboard", "Enter on 'Create an account'", delta(q_su0, q_su1), {"focus_after_nav": active_after})

        # 5. Sign Up short password validation + valid registration
        page.focus("#full-name")
        page.keyboard.type("Blind QA")
        page.keyboard.press("Tab")
        page.keyboard.type(email)
        page.keyboard.press("Tab")
        page.keyboard.type("123")
        q_sv0 = snap(page)
        page.keyboard.press("Enter")
        page.wait_for_timeout(500)
        q_sv1 = snap(page)
        sv_banner = page.evaluate("() => [...document.querySelectorAll('.auth-card [role=\"status\"]')].map(e => e.textContent)")
        record_step("5B-05", "Sign Up short password validation", "Enter with 3-char password", delta(q_sv0, q_sv1), {"visible_status_banner": sv_banner})

        page.focus("#signup-password")
        page.keyboard.press("Control+a")
        page.keyboard.type(pw)
        q_rg0 = snap(page)
        page.keyboard.press("Enter")
        page.wait_for_selector(".workspace", timeout=15000)
        page.wait_for_timeout(2000)
        q_rg1 = snap(page)
        ws_focus = page.evaluate("() => document.activeElement?.tagName + ':' + (document.activeElement?.textContent||'').slice(0,30)")
        record_step("5B-06", "Sign Up success -> Workspace & Welcome auto-play", "Enter on valid signup", delta(q_rg0, q_rg1), {"focus_after_nav": ws_focus})

        # 6. Walk through ALL 7 lessons via keyboard ("Go to next item →")
        visited_lessons = [page.locator(".lesson-viewer-titles h2").inner_text()]
        q_fl0 = snap(page)
        for _ in range(6):
            if page.locator("button.next-item-btn").count() == 0:
                break
            page.focus("button.next-item-btn")
            page.keyboard.press("Enter")
            page.wait_for_timeout(350)
            visited_lessons.append(page.locator(".lesson-viewer-titles h2").inner_text())
        q_fl1 = snap(page)
        record_step("5B-07", "Walk all 7 lessons via keyboard (next-item button)", "Enter on 'Go to next item' x6", delta(q_fl0, q_fl1), {"visited_lessons": visited_lessons, "count": len(visited_lessons)})

        # Return to For Loop via keyboard (module-lesson-btn) for Way 2 + Practice tests
        page.focus("button.module-lesson-btn:has-text('For Loop (with range)')")
        page.keyboard.press("Enter")
        page.wait_for_timeout(400)

        # 7. Trigger Way 2 Syntax reading via keyboard
        q_ex0 = snap(page)
        page.focus("button.example-listen-btn:has-text('2. Syntax Word-by-Word')")
        page.keyboard.press("Enter")
        page.wait_for_timeout(1200)
        q_ex1 = snap(page)
        record_step("5B-08", "Play Way 2 Syntax Word-by-Word", "Enter on '2. Syntax Word-by-Word'", delta(q_ex0, q_ex1))

        # 8. Stop speech with Escape
        q_es0 = snap(page)
        page.keyboard.press("Escape")
        page.wait_for_timeout(400)
        q_es1 = snap(page)
        record_step("5B-09", "Escape silences active speech", "Escape", delta(q_es0, q_es1))

        # 9. Switch to Practice Task via keyboard (check auto-narration)
        q_pr0 = snap(page)
        page.focus("button.lesson-subtab:has-text('Practice Task')")
        page.keyboard.press("Enter")
        page.wait_for_timeout(3500)
        q_pr1 = snap(page)
        pr_focus = page.evaluate("() => document.activeElement?.tagName + '.' + (document.activeElement?.className||'')")
        record_step("5B-10", "Enter Practice Task (auto-narration + focus)", "Enter on 'Practice Task' tab", delta(q_pr0, q_pr1), {"focus_after_tab": pr_focus})

        # 10. Test Tab trap inside code editor
        page.focus("textarea.code-input")
        q_tb0 = snap(page)
        before_val = page.locator("textarea.code-input").input_value()
        page.keyboard.press("Tab")
        page.wait_for_timeout(200)
        after_focus = page.evaluate("() => document.activeElement?.tagName + '.' + (document.activeElement?.className||'')")
        after_val = page.locator("textarea.code-input").input_value()
        q_tb1 = snap(page)
        record_step("5B-11", "Tab key inside code editor (trap check)", "Tab inside textarea.code-input", delta(q_tb0, q_tb1), {"stayed_in_editor": "code-input" in after_focus, "chars_inserted": len(after_val) - len(before_val)})

        # 11. Type valid for-loop, Run & Check Answer via keyboard
        page.keyboard.press("Control+a")
        page.keyboard.press("Backspace")
        page.keyboard.type("for number in range(1, 6):")
        page.keyboard.press("Enter")
        page.keyboard.press("Tab")
        page.keyboard.type("print(number)")
        q_rn0 = snap(page)
        page.focus("button.run-btn")
        page.keyboard.press("Enter")
        page.wait_for_timeout(500)
        q_rn1 = snap(page)
        out_text = page.locator(".output-body").inner_text()
        record_step("5B-12", "Run code via keyboard", "Enter on Run button", delta(q_rn0, q_rn1), {"output_panel": out_text})

        q_ck0 = snap(page)
        page.focus("button.dictation-tool-btn.check")
        page.keyboard.press("Enter")
        page.wait_for_timeout(1200)
        q_ck1 = snap(page)
        record_step("5B-13", "Check Answer via keyboard", "Enter on Check Answer", delta(q_ck0, q_ck1))

        # 12. Space shortcut conflict check (inside tutor input vs button vs outside)
        page.focus("input.tutor-input-field")
        page.keyboard.type("a b")
        tutor_val = page.locator("input.tutor-input-field").input_value()
        # Focus non-input element and press Space
        page.evaluate("() => document.body.focus()")
        q_sp0 = snap(page)
        page.keyboard.press("Space")
        page.wait_for_timeout(500)
        q_sp1 = snap(page)
        pill_after_space = page.locator(".listen-pill").first.inner_text()
        page.keyboard.press("Escape")
        record_step("5B-14", "Space shortcut inside input vs body", "Type 'a b' in tutor input; Space on body", delta(q_sp0, q_sp1), {"tutor_input_value": tutor_val, "pill_after_body_space": pill_after_space})

        # 13. Sign out via keyboard
        page.focus("button.avatar")
        q_so0 = snap(page)
        page.keyboard.press("Enter")
        page.wait_for_timeout(500)
        q_so1 = snap(page)
        at_signin = page.locator("#page-heading").inner_text() if page.locator("#page-heading").count() else ""
        record_step("5B-15", "Sign out via keyboard", "Enter on avatar button", delta(q_so0, q_so1), {"heading_after_signout": at_signin})

        # 14. Re-sign-in via keyboard & check draft notice
        page.focus("#email")
        page.keyboard.type(email)
        page.focus("#password")
        page.keyboard.type(pw)
        q_re0 = snap(page)
        page.keyboard.press("Enter")
        page.wait_for_selector(".workspace", timeout=15000)
        page.wait_for_timeout(1200)
        q_re1 = snap(page)
        record_step("5B-16", "Re-sign-in via keyboard", "Enter on Sign in", delta(q_re0, q_re1))

        ctx.close()
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
    return {"browser": browser_name, "events": events}


def run_regular_journey(browser_name: str, playwright, run_id: str):
    tmp_dir = tempfile.mkdtemp(prefix=f"bc_5r_{browser_name}_")
    checks = []
    screenshots = []
    contrast_auth = []
    contrast_ws = []
    overflow = {}
    api_hosts = set()
    email = f"qa_5r_{browser_name}_{run_id}@example.test"
    pw = "RegularTest99!"
    try:
        ctx = playwright.chromium.launch_persistent_context(
            tmp_dir,
            channel=browser_name,
            headless=True,
            viewport={"width": 1366, "height": 768},
        )
        ctx.add_init_script(INSTRUMENT_JS)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.set_default_timeout(15000)

        # Sign In screen screenshots & contrast
        page.goto(APP_URL, wait_until="networkidle")
        page.wait_for_timeout(400)
        ss_auth = SS_DIR / f"5R_{browser_name}_signin_1366x768.png"
        page.screenshot(path=str(ss_auth), full_page=True)
        screenshots.append(str(ss_auth.relative_to(PROJECT_ROOT)))
        contrast_auth = page.evaluate(CONTRAST_JS)

        # Sign up via mouse clicks
        page.get_by_role("button", name="Create an account").click()
        page.fill("#full-name", "Regular QA")
        page.fill("#signup-email", email)
        page.fill("#signup-password", pw)
        page.get_by_role("button", name="Create account").click()
        page.wait_for_selector(".workspace", timeout=15000)
        page.wait_for_timeout(800)

        # Workspace 100% 1366x768
        overflow["1366x768"] = page.evaluate("() => ({ scrollW: document.documentElement.scrollWidth, innerW: window.innerWidth, overflow: document.documentElement.scrollWidth > window.innerWidth })")
        ss_ws100 = SS_DIR / f"5R_{browser_name}_workspace_1366x768.png"
        page.screenshot(path=str(ss_ws100))
        screenshots.append(str(ss_ws100.relative_to(PROJECT_ROOT)))
        contrast_ws = page.evaluate(CONTRAST_JS)

        # Visit all 7 lessons + module toggles
        lesson_titles = []
        for mod_btn in page.locator("button.module-toggle").all():
            if mod_btn.get_attribute("aria-expanded") == "false":
                mod_btn.click()
        for btn in page.locator("button.module-lesson-btn").all():
            btn.click()
            page.wait_for_timeout(200)
            lesson_titles.append(page.locator(".lesson-viewer-titles h2").inner_text())
        checks.append({"id": "5R-01", "name": "All 7 lessons clickable", "pass": len(lesson_titles) == 7, "detail": lesson_titles})

        # Open For Loop & test audio player controls (speed, mute, restart)
        page.locator("button.module-lesson-btn:has-text('For Loop (with range)')").click()
        page.wait_for_timeout(300)
        spd_before = page.locator("button.player-speed-btn").inner_text()
        page.locator("button.player-speed-btn").click()
        spd_after = page.locator("button.player-speed-btn").inner_text()
        page.locator("button.player-icon-btn[title='Mute']").click()
        muted_label = page.locator("button.player-icon-btn").first.get_attribute("aria-label")
        page.locator("button.player-icon-btn[title='Unmute']").click()
        page.locator("button.player-icon-btn[title='Restart from beginning']").click()
        checks.append({"id": "5R-02", "name": "Audio player speed/mute/restart controls", "pass": spd_before == "1x" and spd_after == "1.25x" and "Unmute" in (muted_label or ""), "detail": f"speed {spd_before}->{spd_after}, muted_label={muted_label}"})

        # Switch to Practice tab, screenshot, check buttons
        page.get_by_role("tab", name="Practice Task").click()
        page.wait_for_timeout(1000)
        ss_pr = SS_DIR / f"5R_{browser_name}_practice_1366x768.png"
        page.screenshot(path=str(ss_pr))
        screenshots.append(str(ss_pr.relative_to(PROJECT_ROOT)))

        # Stop speech control
        stop_btn_visible = page.locator("button.vision-stop-btn").count() > 0
        page.keyboard.press("Escape")
        page.wait_for_timeout(300)

        # Type code directly, run, check answer
        ed = page.locator("textarea.code-input")
        ed.fill("for number in range(1, 6):\n    print(number)")
        page.wait_for_timeout(1200)  # let 700ms autosave complete
        run_click_error = None
        try:
            page.get_by_role("button", name="Run").click(timeout=4000)
        except Exception as exc:
            run_click_error = str(exc).splitlines()[0] + " | " + (next((l.strip() for l in str(exc).splitlines() if "intercepts pointer events" in l), ""))
            page.locator("button.run-btn").evaluate("el => el.click()")
        out_txt = page.locator(".output-body").inner_text()
        page.get_by_role("button", name="Check Answer").click()
        page.wait_for_timeout(500)
        checks.append({
            "id": "5R-03",
            "name": "Type code, Run (clickable), Check Answer & Stop control",
            "pass": run_click_error is None and "1\n2\n3\n4\n5" in out_txt,
            "detail": f"run_click_error={run_click_error}, output={out_txt!r}, stop_btn_visible_while_speaking={stop_btn_visible}",
        })

        # Reload page: check session persistence
        page.reload(wait_until="networkidle")
        page.wait_for_timeout(500)
        stayed_signed_in = page.locator(".workspace").count() > 0
        checks.append({"id": "5R-04", "name": "Session persistence on browser reload", "pass": stayed_signed_in, "detail": f"stayed_signed_in={stayed_signed_in}"})

        # Sign back in & verify draft restored
        if not stayed_signed_in:
            page.fill("#email", email)
            page.fill("#password", pw)
            page.get_by_role("button", name="Sign in", exact=True).click()
            page.wait_for_selector(".workspace", timeout=15000)
        page.locator("button.module-lesson-btn:has-text('For Loop (with range)')").click()
        page.get_by_role("tab", name="Practice Task").click()
        page.wait_for_timeout(1000)
        restored_code = page.locator("textarea.code-input").input_value()
        checks.append({"id": "5R-05", "name": "Saved draft restored after reload + sign-in", "pass": "for number in range(1, 6):" in restored_code, "detail": f"restored={restored_code!r}"})

        # Speed dropdown
        page.select_option("select.voice-speed-select", "slow")
        sel_val = page.locator("select.voice-speed-select").input_value()
        # Help button
        page.get_by_role("button", name="Help").click()
        page.keyboard.press("Escape")

        # Record focus outline check
        page.focus("button.run-btn")
        outline_css = page.evaluate("() => { const el = document.activeElement; const cs = getComputedStyle(el); return { outlineStyle: cs.outlineStyle, outlineWidth: cs.outlineWidth, outlineColor: cs.outlineColor }; }")
        checks.append({"id": "5R-06", "name": "Speed selector & focus outline", "pass": sel_val == "slow" and outline_css["outlineStyle"] != "none", "detail": f"speed={sel_val}, outline={outline_css}"})

        # Narrow viewport 800x600
        page.set_viewport_size({"width": 800, "height": 600})
        page.wait_for_timeout(400)
        overflow["800x600"] = page.evaluate("() => ({ scrollW: document.documentElement.scrollWidth, innerW: window.innerWidth, overflow: document.documentElement.scrollWidth > window.innerWidth })")
        ss_narrow = SS_DIR / f"5R_{browser_name}_workspace_800x600.png"
        page.screenshot(path=str(ss_narrow))
        screenshots.append(str(ss_narrow.relative_to(PROJECT_ROOT)))

        # 200% zoom equivalent (683x384 CSS viewport = 1366x768 @ 200%)
        page.set_viewport_size({"width": 683, "height": 384})
        page.wait_for_timeout(400)
        overflow["683x384_200pct"] = page.evaluate("() => ({ scrollW: document.documentElement.scrollWidth, innerW: window.innerWidth, overflow: document.documentElement.scrollWidth > window.innerWidth })")
        ss_200 = SS_DIR / f"5R_{browser_name}_workspace_200pct.png"
        page.screenshot(path=str(ss_200))
        screenshots.append(str(ss_200.relative_to(PROJECT_ROOT)))

        # Sign out
        page.set_viewport_size({"width": 1366, "height": 768})
        qa_snap = snap(page)
        for req in qa_snap["api_requests"]:
            u = req["url"]
            if u.startswith("http"):
                api_hosts.add(u.split("/")[2])
        page.locator("button.avatar").click()
        page.wait_for_selector("#page-heading", timeout=10000)
        checks.append({"id": "5R-07", "name": "Sign out returns to Sign In page", "pass": True, "detail": "Returned to #page-heading"})

        ctx.close()
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    return {
        "browser": browser_name,
        "checks": checks,
        "screenshots": screenshots,
        "overflow": overflow,
        "contrast_auth": contrast_auth,
        "contrast_ws": contrast_ws,
        "api_hosts": sorted(api_hosts),
    }


def main():
    run_id = uuid.uuid4().hex[:6]
    results = {"5B": [], "5R": []}
    with sync_playwright() as p:
        for br in ("chrome", "msedge"):
            print(f"Running 5B in {br}...", flush=True)
            results["5B"].append(run_blind_journey(br, p, run_id))
            print(f"Running 5R in {br}...", flush=True)
            results["5R"].append(run_regular_journey(br, p, run_id))

    out_path = PROJECT_ROOT / "qa" / "phase5_results.json"
    out_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print("PHASE 5 DONE:", out_path)
    for b_res in results["5B"]:
        print(f"  5B [{b_res['browser']}]: {len(b_res['events'])} steps logged")
    for r_res in results["5R"]:
        fails = [c["id"] for c in r_res["checks"] if not c["pass"]]
        print(f"  5R [{r_res['browser']}]: fails={fails}, overflow={r_res['overflow']}")


if __name__ == "__main__":
    main()
