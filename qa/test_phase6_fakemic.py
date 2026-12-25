"""Phase 6 (Browser Synthetic Fake-Mic) QA: Chrome & Edge MediaRecorder -> /api/stt -> UI.

EXPLICIT LABEL: Uses synthetic Piper-generated WAV files injected via Chromium flags:
  --use-fake-device-for-media-stream
  --use-fake-ui-for-media-stream
  --use-file-for-fake-audio-capture=<wav>
This is NOT a real microphone test and does NOT test real room noise or Egyptian accents.
"""

from __future__ import annotations

import json
import shutil
import tempfile
import uuid
from pathlib import Path

from playwright.sync_api import sync_playwright

PROJECT_ROOT = Path(__file__).resolve().parents[1]
WAV_DIR = PROJECT_ROOT / "qa" / "wavs"
APP_URL = "http://localhost:5173"


def run_clip(playwright, browser_name: str, wav_path: Path, mode: str, expected_substr: str, run_id: str):
    tmp_dir = tempfile.mkdtemp(prefix=f"bc_fm_{browser_name}_")
    try:
        ctx = playwright.chromium.launch_persistent_context(
            tmp_dir,
            channel=browser_name,
            headless=True,
            viewport={"width": 1366, "height": 768},
            args=[
                "--use-fake-device-for-media-stream",
                "--use-fake-ui-for-media-stream",
                f"--use-file-for-fake-audio-capture={wav_path}",
            ],
        )
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.set_default_timeout(20000)

        stt_hits = []
        page.on("response", lambda r: stt_hits.append((r.status, r.url)) if "/api/stt" in r.url else None)

        page.goto(APP_URL, wait_until="networkidle")
        email = f"qa_fm_{browser_name}_{wav_path.stem}_{run_id}@example.test"
        page.get_by_role("button", name="Create an account").click()
        page.fill("#full-name", "FakeMic QA")
        page.fill("#signup-email", email)
        page.fill("#signup-password", "FakeMicTest99!")
        page.get_by_role("button", name="Create account").click()
        page.wait_for_selector(".workspace", timeout=15000)
        page.wait_for_timeout(500)
        page.keyboard.press("Escape")

        if mode == "command":
            page.keyboard.press("Alt+v")
            page.wait_for_timeout(5000)  # let VAD capture & /api/stt complete
            # Check if tab switched or heading changed
            state = {
                "active_tab": page.locator(".lesson-subtab.is-active").inner_text() if page.locator(".lesson-subtab.is-active").count() else "",
                "heading": page.locator(".lesson-viewer-titles h2").inner_text(),
                "stt_hits": stt_hits,
            }
            passed = expected_substr.lower() in json.dumps(state).lower()
        else:
            page.locator("button.module-lesson-btn:has-text('For Loop (with range)')").click()
            page.get_by_role("tab", name="Practice Task").click()
            page.wait_for_timeout(600)
            page.keyboard.press("Escape")
            page.keyboard.press("Alt+d")
            page.wait_for_timeout(8500)  # prompt speech + fake-mic capture + /api/stt + /api/editor/dictate
            code = page.locator("textarea.code-input").input_value()
            page.keyboard.press("Escape")
            state = {"code": code, "stt_hits": stt_hits}
            passed = expected_substr in code

        ctx.close()
        return {"browser": browser_name, "wav": wav_path.name, "mode": mode, "expected": expected_substr, "actual": state, "pass": passed, "synthetic_fake_mic": True}
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def main():
    run_id = uuid.uuid4().hex[:6]
    clips = [
        (WAV_DIR / "V01.wav", "command", "Practice Task"),
        (WAV_DIR / "V05.wav", "command", "While Loop"),
        (WAV_DIR / "V13.wav", "dictation", "count = 3"),
        (WAV_DIR / "V19.wav", "dictation", 'name = "Ada"'),
    ]
    out = []
    with sync_playwright() as p:
        for br in ("chrome", "msedge"):
            for wav_path, mode, exp in clips:
                if not wav_path.is_file():
                    out.append({"browser": br, "wav": wav_path.name, "mode": mode, "pass": False, "actual": "WAV missing", "synthetic_fake_mic": True})
                    continue
                print(f"FakeMic [{br}] {wav_path.name} ({mode})...", flush=True)
                out.append(run_clip(p, br, wav_path, mode, exp, run_id))

    (PROJECT_ROOT / "qa" / "phase6_fakemic_results.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    passed = sum(1 for r in out if r["pass"])
    print(f"PHASE 6 FAKE-MIC DONE: {passed}/{len(out)} PASS")
    for r in out:
        print(f"  {'PASS' if r['pass'] else 'FAIL'} [{r['browser']}] {r['wav']}: {r['actual']}")


if __name__ == "__main__":
    main()
