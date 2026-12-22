// Lightweight Web Audio API earcons for blind-accessible voice feedback.

let sharedAudioCtx = null;

function getAudioContext() {
  if (typeof window === "undefined") return null;
  const Ctx = window.AudioContext || window.webkitAudioContext;
  if (!Ctx) return null;
  if (!sharedAudioCtx) {
    sharedAudioCtx = new Ctx();
  }
  if (sharedAudioCtx.state === "suspended") {
    sharedAudioCtx.resume().catch(() => {});
  }
  return sharedAudioCtx;
}

function playToneSequence(steps) {
  try {
    const ctx = getAudioContext();
    if (!ctx) return;
    const now = ctx.currentTime;

    for (const { freq, startOffset, duration, gainValue = 0.08, type = "sine" } of steps) {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = type;
      osc.frequency.setValueAtTime(freq, now + startOffset);

      gain.gain.setValueAtTime(0.0001, now + startOffset);
      gain.gain.exponentialRampToValueAtTime(gainValue, now + startOffset + 0.015);
      gain.gain.exponentialRampToValueAtTime(0.0001, now + startOffset + duration);

      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(now + startOffset);
      osc.stop(now + startOffset + duration + 0.02);
    }
  } catch {
    // Ignore audio context errors in restricted environments.
  }
}

export function playWakeChime() {
  playToneSequence([
    { freq: 523.25, startOffset: 0, duration: 0.09, gainValue: 0.08 },
    { freq: 783.99, startOffset: 0.08, duration: 0.14, gainValue: 0.09 },
  ]);
}

export function playAckTone() {
  playToneSequence([
    { freq: 659.25, startOffset: 0, duration: 0.08, gainValue: 0.06 },
  ]);
}

export function playStopTone() {
  playToneSequence([
    { freq: 523.25, startOffset: 0, duration: 0.07, gainValue: 0.06 },
    { freq: 349.23, startOffset: 0.06, duration: 0.11, gainValue: 0.06 },
  ]);
}

export function playErrorTone() {
  playToneSequence([
    { freq: 311.13, startOffset: 0, duration: 0.1, gainValue: 0.07, type: "triangle" },
    { freq: 261.63, startOffset: 0.11, duration: 0.14, gainValue: 0.07, type: "triangle" },
  ]);
}
