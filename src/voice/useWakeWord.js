import { useEffect, useRef } from "react";

const WAKE_REGEX =
  /(?:^|\b)(?:uh+|um+)?\s*(?:(?:hey|hi|okay|ok|hello|yo|a)[\s,]+)?(?:vision|mission|version|pigeon|fishing)\b[\s,.:;!?-]*(.*)$/i;

const STANDALONE_VISION_REGEX =
  /^\s*(?:vision|hey vision|hi vision|okay vision|ok vision)\b[\s,.:;!?-]*(.*)$/i;

export function extractWakeCommand(transcript) {
  const raw = (transcript || "").trim();
  if (!raw) return { matched: false, inlineCommand: "" };

  const match = raw.match(WAKE_REGEX) || raw.match(STANDALONE_VISION_REGEX);
  if (!match) {
    return { matched: false, inlineCommand: "" };
  }

  const inlineCommand = (match[1] || "").trim();
  return { matched: true, inlineCommand };
}

export function isWakeRecognitionSupported() {
  if (typeof window === "undefined") return false;
  return Boolean(window.SpeechRecognition || window.webkitSpeechRecognition);
}

/**
 * Continuous lightweight wake-word listener for "Hey, Vision".
 * Pauses automatically while the assistant is capturing a command, processing,
 * or within a brief echo cooldown after speaking.
 */
export function useWakeWord({
  enabled,
  paused,
  ignoreUntilRef,
  onWakeOnly,
  onInlineCommand,
  onPermissionError,
}) {
  const recognitionRef = useRef(null);
  const restartTimerRef = useRef(null);
  const inlineDelayTimerRef = useRef(null);
  const backoffMsRef = useRef(300);
  const triggeredThisUtteranceRef = useRef(false);

  const callbacksRef = useRef({
    onWakeOnly,
    onInlineCommand,
    onPermissionError,
  });
  callbacksRef.current = { onWakeOnly, onInlineCommand, onPermissionError };

  const activeFlagsRef = useRef({ enabled, paused });
  activeFlagsRef.current = { enabled, paused };

  useEffect(() => {
    function clearTimers() {
      if (restartTimerRef.current) {
        clearTimeout(restartTimerRef.current);
        restartTimerRef.current = null;
      }
      if (inlineDelayTimerRef.current) {
        clearTimeout(inlineDelayTimerRef.current);
        inlineDelayTimerRef.current = null;
      }
    }

    function stopRecognition() {
      clearTimers();
      const rec = recognitionRef.current;
      recognitionRef.current = null;
      if (rec) {
        try {
          rec.onend = null;
          rec.onerror = null;
          rec.onresult = null;
          rec.stop();
        } catch {
          // Ignore stop errors when already stopped.
        }
      }
    }

    if (!enabled || paused || !isWakeRecognitionSupported()) {
      stopRecognition();
      return undefined;
    }

    let cancelled = false;

    function startRecognition() {
      if (cancelled || !activeFlagsRef.current.enabled || activeFlagsRef.current.paused) {
        return;
      }

      const SpeechRecognition =
        window.SpeechRecognition || window.webkitSpeechRecognition;
      if (!SpeechRecognition) return;

      const rec = new SpeechRecognition();
      rec.lang = "en-US";
      rec.continuous = true;
      rec.interimResults = true;
      rec.maxAlternatives = 1;
      triggeredThisUtteranceRef.current = false;
      recognitionRef.current = rec;

      rec.onresult = (event) => {
        if (cancelled || triggeredThisUtteranceRef.current) return;
        if (ignoreUntilRef?.current && Date.now() < ignoreUntilRef.current) {
          return;
        }

        const latestIdx = event.results.length - 1;
        if (latestIdx < 0) return;
        const result = event.results[latestIdx];
        const transcript = (result?.[0]?.transcript || "").trim();
        if (!transcript) return;

        const { matched, inlineCommand } = extractWakeCommand(transcript);
        if (!matched) return;

        backoffMsRef.current = 300;

        if (result.isFinal) {
          triggeredThisUtteranceRef.current = true;
          stopRecognition();
          if (inlineCommand.length >= 2) {
            callbacksRef.current.onInlineCommand?.(inlineCommand);
          } else {
            callbacksRef.current.onWakeOnly?.();
          }
          return;
        }

        // Interim match: give the student a brief window to finish an inline command,
        // otherwise trigger active capture immediately.
        if (inlineDelayTimerRef.current) {
          clearTimeout(inlineDelayTimerRef.current);
        }

        const waitMs = inlineCommand.length >= 2 ? 750 : 500;
        inlineDelayTimerRef.current = setTimeout(() => {
          if (cancelled || triggeredThisUtteranceRef.current) return;
          triggeredThisUtteranceRef.current = true;
          stopRecognition();
          if (inlineCommand.length >= 2) {
            callbacksRef.current.onInlineCommand?.(inlineCommand);
          } else {
            callbacksRef.current.onWakeOnly?.();
          }
        }, waitMs);
      };

      rec.onerror = (event) => {
        if (cancelled) return;
        if (event.error === "not-allowed" || event.error === "service-not-allowed") {
          stopRecognition();
          callbacksRef.current.onPermissionError?.(
            "Microphone permission is blocked. Allow microphone access in your browser to use Hey Vision."
          );
          return;
        }
        if (event.error !== "no-speech" && event.error !== "aborted") {
          backoffMsRef.current = Math.min(4000, backoffMsRef.current * 2);
        }
      };

      rec.onend = () => {
        if (recognitionRef.current === rec) {
          recognitionRef.current = null;
        }
        if (
          cancelled ||
          triggeredThisUtteranceRef.current ||
          !activeFlagsRef.current.enabled ||
          activeFlagsRef.current.paused
        ) {
          return;
        }
        const delay = backoffMsRef.current;
        restartTimerRef.current = setTimeout(() => {
          restartTimerRef.current = null;
          startRecognition();
        }, delay);
      };

      try {
        rec.start();
      } catch {
        backoffMsRef.current = Math.min(4000, backoffMsRef.current * 2);
        restartTimerRef.current = setTimeout(() => {
          restartTimerRef.current = null;
          startRecognition();
        }, backoffMsRef.current);
      }
    }

    startRecognition();

    return () => {
      cancelled = true;
      stopRecognition();
    };
  }, [enabled, paused, ignoreUntilRef]);
}
