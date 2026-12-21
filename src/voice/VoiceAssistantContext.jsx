import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import {
  playAckTone,
  playErrorTone,
  playStopTone,
  playWakeChime,
} from "./audioCues.js";
import { isWakeRecognitionSupported, useWakeWord } from "./useWakeWord.js";

export const API_BASE = import.meta.env.VITE_API_URL || "http://localhost:8000";

export const SPEECH_RATE_PRESETS = {
  slow: { label: "Slow (Clear)", lengthScale: 1.42, browserRate: 0.75 },
  calm: { label: "Calm (Default)", lengthScale: 1.18, browserRate: 0.9 },
  normal: { label: "Normal", lengthScale: 1.04, browserRate: 0.98 },
};

const SPEECH_THRESHOLD_RMS = 0.015;
const SILENCE_STOP_MS = 1400;
const NO_SPEECH_TIMEOUT_MS = 6000;
const MAX_RECORD_MS = 15000;

const VoiceAssistantContext = createContext(null);

function pickPreferredEnglishVoice(voices) {
  if (!Array.isArray(voices) || voices.length === 0) return null;
  const enVoices = voices.filter(
    (v) => v.lang && v.lang.toLowerCase().startsWith("en")
  );
  return (
    enVoices.find((v) => /natural|neural|google|aria|jenny|guy/i.test(v.name)) ||
    enVoices[0] ||
    null
  );
}

function localQuickMatch(rawText) {
  const norm = (rawText || "").toLowerCase().trim();
  if (/^(hey\s+vision[,\s]*)?(stop|quiet|be quiet|silence|cancel)\.?$/.test(norm)) {
    return {
      actions: [
        { type: "audio.stop", params: {} },
        { type: "tutor.stop", params: {} },
      ],
      spoken_response: "",
    };
  }
  return null;
}

export function VoiceAssistantProvider({ children }) {
  const [voiceCapabilities, setVoiceCapabilities] = useState({
    faster_whisper_available: false,
    piper_available: false,
  });
  const [speechRate, setSpeechRateState] = useState("calm");
  const [assistantState, setAssistantState] = useState("idle"); // idle | standby | listening | processing | speaking
  const [handsFreeEnabled, setHandsFreeEnabled] = useState(false);
  const [wakeWordArmed, setWakeWordArmed] = useState(false);
  const [announceText, setAnnounceText] = useState("");
  const [micError, setMicError] = useState("");
  const [lastSpokenText, setLastSpokenText] = useState("");

  const speechRateRef = useRef("calm");
  const voiceCapabilitiesRef = useRef(voiceCapabilities);
  voiceCapabilitiesRef.current = voiceCapabilities;
  const handsFreeRef = useRef(handsFreeEnabled);
  handsFreeRef.current = handsFreeEnabled;
  const assistantStateRef = useRef(assistantState);
  assistantStateRef.current = assistantState;
  const wakeWordArmedRef = useRef(wakeWordArmed);
  wakeWordArmedRef.current = wakeWordArmed;
  const lastSpokenRef = useRef("");

  // Speech playback refs
  const speechEpochRef = useRef(0);
  const speechPauseTimerRef = useRef(null);
  const speechQueueRef = useRef([]);
  const speechPrefetchRef = useRef([]);
  const isSpeakingQueueRef = useRef(false);
  const audioRef = useRef(null);
  const audioUrlRef = useRef(null);
  const ignoreWakeUntilRef = useRef(0);

  // Active recording refs
  const activeMediaRecorderRef = useRef(null);
  const activeStreamRef = useRef(null);
  const activeVadTimerRef = useRef(null);
  const activeVadCtxRef = useRef(null);
  const activeSingleRecRef = useRef(null);
  const captureCancelledRef = useRef(false);
  const captureOptionsRef = useRef(null);

  // Action & interrupter registries
  const actionsRef = useRef({});
  const appStateRef = useRef({ view: "signin" });
  const interruptersRef = useRef(new Set());

  const wakeSupported = useMemo(() => isWakeRecognitionSupported(), []);

  useEffect(() => {
    let active = true;
    async function loadHealth() {
      try {
        const res = await fetch(`${API_BASE}/api/health`);
        if (res.ok) {
          const data = await res.json();
          if (active && data?.voice) {
            setVoiceCapabilities(data.voice);
          }
        }
      } catch {
        // Fallback to browser Web Speech API when backend is unreachable.
      }
    }
    loadHealth();
    return () => {
      active = false;
    };
  }, []);

  const setSpeechRate = useCallback((nextRate) => {
    const valid = SPEECH_RATE_PRESETS[nextRate] ? nextRate : "calm";
    speechRateRef.current = valid;
    setSpeechRateState(valid);
    return valid;
  }, []);

  const setIdleOrStandby = useCallback(() => {
    setAssistantState(handsFreeRef.current ? "standby" : "idle");
  }, []);

  const setAnnounce = useCallback((text) => {
    if (typeof text === "string") {
      setAnnounceText(text);
    }
  }, []);

  const cancelSpeech = useCallback(() => {
    speechEpochRef.current += 1;
    speechQueueRef.current = [];
    speechPrefetchRef.current = [];
    isSpeakingQueueRef.current = false;

    if (speechPauseTimerRef.current) {
      clearTimeout(speechPauseTimerRef.current);
      speechPauseTimerRef.current = null;
    }
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current.src = "";
      audioRef.current = null;
    }
    if (audioUrlRef.current) {
      URL.revokeObjectURL(audioUrlRef.current);
      audioUrlRef.current = null;
    }
    if (typeof window !== "undefined" && window.speechSynthesis) {
      window.speechSynthesis.cancel();
    }
    if (assistantStateRef.current === "speaking") {
      setIdleOrStandby();
    }
  }, [setIdleOrStandby]);

  const scheduleNextSentence = useCallback(
    (epoch, onFinished) => {
      if (speechEpochRef.current !== epoch) return;

      if (speechQueueRef.current.length === 0) {
        isSpeakingQueueRef.current = false;
        ignoreWakeUntilRef.current = Date.now() + 450;
        if (assistantStateRef.current === "speaking") {
          setIdleOrStandby();
        }
        if (onFinished) onFinished();
        return;
      }

      pumpSpeechQueue(onFinished);
    },
    [setIdleOrStandby]
  );

  function speakWithBrowser(text, epoch, onFinished) {
    if (typeof window === "undefined" || !window.speechSynthesis) {
      speechQueueRef.current = [];
      isSpeakingQueueRef.current = false;
      if (assistantStateRef.current === "speaking") {
        setIdleOrStandby();
      }
      if (onFinished) onFinished();
      return;
    }

    const preset =
      SPEECH_RATE_PRESETS[speechRateRef.current] || SPEECH_RATE_PRESETS.calm;
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.rate = preset.browserRate;

    const preferred = pickPreferredEnglishVoice(
      window.speechSynthesis.getVoices()
    );
    if (preferred) {
      utterance.voice = preferred;
    }

    const next = () => scheduleNextSentence(epoch, onFinished);
    utterance.onend = next;
    utterance.onerror = next;
    window.speechSynthesis.speak(utterance);
  }

  function prefetchPiperAudio(text, epoch) {
    if (!voiceCapabilitiesRef.current.piper_available) return;

    const promise = fetch(`${API_BASE}/api/tts`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        text,
        length_scale:
          (SPEECH_RATE_PRESETS[speechRateRef.current] || SPEECH_RATE_PRESETS.calm)
            .lengthScale,
      }),
    })
      .then(async (res) => (res.ok ? res.blob() : null))
      .catch(() => null);

    speechPrefetchRef.current.push({ text, epoch, promise });
  }

  async function pumpSpeechQueue(onFinished) {
    if (speechQueueRef.current.length === 0) {
      isSpeakingQueueRef.current = false;
      if (assistantStateRef.current === "speaking") {
        setIdleOrStandby();
      }
      if (onFinished) onFinished();
      return;
    }

    const epoch = speechEpochRef.current;
    isSpeakingQueueRef.current = true;
    setAssistantState("speaking");

    const nextText = speechQueueRef.current.shift();
    const preset =
      SPEECH_RATE_PRESETS[speechRateRef.current] || SPEECH_RATE_PRESETS.calm;
    const prefetched =
      speechPrefetchRef.current[0]?.text === nextText
        ? speechPrefetchRef.current.shift()
        : null;

    if (voiceCapabilitiesRef.current.piper_available) {
      try {
        const blob = prefetched
          ? await prefetched.promise
          : await fetch(`${API_BASE}/api/tts`, {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({
                text: nextText,
                length_scale: preset.lengthScale,
              }),
            }).then(async (res) => (res.ok ? res.blob() : null));

        if (speechEpochRef.current !== epoch) return;

        if (blob) {
          if (speechEpochRef.current !== epoch) return;

          const url = URL.createObjectURL(blob);
          audioUrlRef.current = url;
          const audio = new Audio(url);
          audioRef.current = audio;
          let clipSettled = false;

          const cleanupClip = () => {
            if (audioUrlRef.current === url) {
              URL.revokeObjectURL(url);
              audioUrlRef.current = null;
            }
            if (audioRef.current === audio) {
              audioRef.current = null;
            }
            audio.onended = null;
            audio.onerror = null;
          };

          const finishClip = () => {
            if (clipSettled) return;
            clipSettled = true;
            cleanupClip();
            scheduleNextSentence(epoch, onFinished);
          };

          const retryClipInBrowser = () => {
            if (clipSettled) return;
            clipSettled = true;
            audio.pause();
            cleanupClip();
            if (speechEpochRef.current === epoch) {
              speakWithBrowser(nextText, epoch, onFinished);
            }
          };

          audio.onended = finishClip;
          audio.onerror = retryClipInBrowser;
          try {
            await audio.play();
          } catch {
            retryClipInBrowser();
          }
          return;
        }
      } catch {
        if (speechEpochRef.current !== epoch) return;
      }
    }

    speakWithBrowser(nextText, epoch, onFinished);
  }

  const speakText = useCallback((text, onFinished) => {
    const clean = (text || "").trim();
    if (!clean) {
      if (onFinished) onFinished();
      return;
    }
    lastSpokenRef.current = clean;
    setLastSpokenText(clean);
    cancelSpeech();
    speechQueueRef.current.push(clean);
    prefetchPiperAudio(clean, speechEpochRef.current);
    pumpSpeechQueue(onFinished);
  }, [cancelSpeech]);

  const speakSequence = useCallback((sentences, onFinished) => {
    const items = (Array.isArray(sentences) ? sentences : [sentences])
      .map((s) => (typeof s === "string" ? s.trim() : ""))
      .filter(Boolean);
    if (items.length === 0) {
      if (onFinished) onFinished();
      return;
    }
    const combined = items.join(" ");
    lastSpokenRef.current = combined;
    setLastSpokenText(combined);
    cancelSpeech();
    const epoch = speechEpochRef.current;
    for (const item of items) {
      speechQueueRef.current.push(item);
      prefetchPiperAudio(item, epoch);
    }
    pumpSpeechQueue(onFinished);
  }, [cancelSpeech]);

  const enqueueSpeechSentence = useCallback((sentence) => {
    const clean = (sentence || "").trim();
    if (!clean) return;
    lastSpokenRef.current = lastSpokenRef.current
      ? `${lastSpokenRef.current} ${clean}`
      : clean;
    setLastSpokenText(lastSpokenRef.current);
    speechQueueRef.current.push(clean);
    prefetchPiperAudio(clean, speechEpochRef.current);
    if (!isSpeakingQueueRef.current) {
      pumpSpeechQueue();
    }
  }, []);

  const repeatLastSpoken = useCallback(() => {
    const text = lastSpokenRef.current;
    if (!text) {
      speakText("I have not spoken anything yet.");
      return;
    }
    speakText(text);
  }, [speakText]);

  const cleanupActiveCapture = useCallback((cancelled = false) => {
    captureCancelledRef.current = cancelled;
    if (cancelled) {
      captureOptionsRef.current = null;
    }
    if (activeVadTimerRef.current) {
      clearInterval(activeVadTimerRef.current);
      activeVadTimerRef.current = null;
    }
    if (activeVadCtxRef.current) {
      activeVadCtxRef.current.close().catch(() => {});
      activeVadCtxRef.current = null;
    }
    if (activeMediaRecorderRef.current) {
      try {
        if (activeMediaRecorderRef.current.state !== "inactive") {
          activeMediaRecorderRef.current.stop();
        }
      } catch {
        // Ignore recorder stop errors.
      }
      activeMediaRecorderRef.current = null;
    }
    if (activeStreamRef.current) {
      activeStreamRef.current.getTracks().forEach((t) => t.stop());
      activeStreamRef.current = null;
    }
    if (activeSingleRecRef.current) {
      try {
        activeSingleRecRef.current.onend = null;
        activeSingleRecRef.current.onerror = null;
        activeSingleRecRef.current.onresult = null;
        activeSingleRecRef.current.stop();
      } catch {
        // Ignore speech recognition stop errors.
      }
      activeSingleRecRef.current = null;
    }
  }, []);

  const interruptAll = useCallback((reason = "user") => {
    cleanupActiveCapture(true);
    cancelSpeech();
    for (const fn of interruptersRef.current) {
      try {
        fn(reason);
      } catch {
        // Keep interrupting remaining handlers.
      }
    }
    setIdleOrStandby();
  }, [cleanupActiveCapture, cancelSpeech, setIdleOrStandby]);

  const registerInterrupter = useCallback((fn) => {
    interruptersRef.current.add(fn);
    return () => {
      interruptersRef.current.delete(fn);
    };
  }, []);

  const registerActions = useCallback((handlers) => {
    const keys = Object.keys(handlers || {});
    for (const key of keys) {
      actionsRef.current[key] = handlers[key];
    }
    return () => {
      for (const key of keys) {
        if (actionsRef.current[key] === handlers[key]) {
          delete actionsRef.current[key];
        }
      }
    };
  }, []);

  const updateAppState = useCallback((slice) => {
    appStateRef.current = {
      ...appStateRef.current,
      ...(slice || {}),
    };
  }, []);

  const processVoiceUtterance = useCallback(
    async (rawText) => {
      const utterance = (rawText || "").trim();
      if (!utterance) {
        setIdleOrStandby();
        return;
      }

      setAssistantState("processing");
      setMicError("");
      setAnnounce(`Heard: ${utterance}`);

      let routed = localQuickMatch(utterance);
      if (!routed) {
        try {
          const res = await fetch(`${API_BASE}/api/assistant/route`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              utterance,
              app_state: appStateRef.current,
            }),
          });
          if (res.ok) {
            routed = await res.json();
          }
        } catch {
          routed = null;
        }
      }

      if (!routed || !Array.isArray(routed.actions) || routed.actions.length === 0) {
        routed = {
          actions: [{ type: "tutor.ask", params: { question: utterance } }],
          spoken_response: "",
        };
      }

      const feedbackParts = [];
      let delegatedToTutor = false;
      let silenced = false;

      for (const action of routed.actions) {
        if (!action?.type) continue;
        if (action.type === "tutor.ask") delegatedToTutor = true;
        if (action.type === "tutor.stop") silenced = true;

        const handler = actionsRef.current[action.type];
        if (handler) {
          try {
            const result = await handler(action.params || {});
            if (typeof result === "string" && result.trim()) {
              feedbackParts.push(result.trim());
            }
          } catch {
            // Continue executing remaining actions.
          }
        } else if (action.type === "tutor.repeat") {
          repeatLastSpoken();
          return;
        } else if (action.type === "tutor.stop") {
          interruptAll();
          return;
        }
      }

      if (silenced) {
        playStopTone();
        setAnnounce("Stopped.");
        setIdleOrStandby();
        return;
      }

      if (delegatedToTutor) {
        return;
      }

      const spoken =
        feedbackParts.join(" ").trim() || (routed.spoken_response || "").trim();
      if (spoken) {
        setAnnounce(spoken);
        speakText(spoken);
      } else {
        playAckTone();
        setIdleOrStandby();
      }
    },
    [interruptAll, repeatLastSpoken, setAnnounce, setIdleOrStandby, speakText]
  );

  const stopCommandCapture = useCallback(() => {
    if (activeMediaRecorderRef.current) {
      captureCancelledRef.current = false;
      if (activeVadTimerRef.current) {
        clearInterval(activeVadTimerRef.current);
        activeVadTimerRef.current = null;
      }
      if (activeVadCtxRef.current) {
        activeVadCtxRef.current.close().catch(() => {});
        activeVadCtxRef.current = null;
      }
      try {
        if (activeMediaRecorderRef.current.state !== "inactive") {
          activeMediaRecorderRef.current.stop();
        }
      } catch {
        // Ignore stop errors.
      }
      return;
    }

    if (activeSingleRecRef.current) {
      try {
        activeSingleRecRef.current.stop();
      } catch {
        // Ignore stop errors.
      }
      setIdleOrStandby();
    }
  }, [setIdleOrStandby]);

  const startBrowserSingleCapture = useCallback(() => {
    const SpeechRecognition =
      window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
      const msg = "Voice capture is not supported in this browser.";
      setMicError(msg);
      setAnnounce(msg);
      playErrorTone();
      setIdleOrStandby();
      return;
    }

    const rec = new SpeechRecognition();
    activeSingleRecRef.current = rec;
    rec.lang = "en-US";
    rec.continuous = false;
    rec.interimResults = false;

    let handled = false;
    setAssistantState("listening");
    setAnnounce("Listening. Speak your command or question now.");

    rec.onresult = (event) => {
      if (handled) return;
      const transcript = (event.results?.[0]?.[0]?.transcript || "").trim();
      if (transcript) {
        handled = true;
        activeSingleRecRef.current = null;
        const opts = captureOptionsRef.current;
        captureOptionsRef.current = null;
        if (opts?.onTranscript) {
          Promise.resolve(opts.onTranscript(transcript)).catch(() => {
            setIdleOrStandby();
          });
        } else {
          processVoiceUtterance(transcript);
        }
      }
    };

    rec.onerror = (event) => {
      activeSingleRecRef.current = null;
      if (event.error === "not-allowed") {
        setMicError("Microphone permission was denied.");
        captureOptionsRef.current = null;
        setIdleOrStandby();
        return;
      }
      if (event.error === "no-speech" && captureOptionsRef.current?.onNoSpeech) {
        handled = true;
        const opts = captureOptionsRef.current;
        captureOptionsRef.current = null;
        opts.onNoSpeech();
        return;
      }
      captureOptionsRef.current = null;
      setIdleOrStandby();
    };

    rec.onend = () => {
      activeSingleRecRef.current = null;
      if (!handled) {
        const opts = captureOptionsRef.current;
        captureOptionsRef.current = null;
        if (!captureCancelledRef.current && opts?.onNoSpeech) {
          opts.onNoSpeech();
        } else {
          setIdleOrStandby();
        }
      }
    };

    try {
      rec.start();
    } catch {
      activeSingleRecRef.current = null;
      captureOptionsRef.current = null;
      setIdleOrStandby();
    }
  }, [processVoiceUtterance, setAnnounce, setIdleOrStandby]);

  const startCommandCapture = useCallback(async (options) => {
    const captureOpts =
      options && typeof options === "object" && !("nativeEvent" in options)
        ? options
        : null;

    if (assistantStateRef.current === "listening" && !captureOpts) {
      stopCommandCapture();
      return;
    }

    interruptAll(captureOpts ? "capture" : "user");
    captureOptionsRef.current = captureOpts;
    playWakeChime();
    setMicError("");

    const canUseWhisper =
      voiceCapabilitiesRef.current.faster_whisper_available &&
      Boolean(navigator.mediaDevices?.getUserMedia) &&
      typeof window.MediaRecorder !== "undefined";

    if (!canUseWhisper) {
      startBrowserSingleCapture();
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      });
      activeStreamRef.current = stream;
      captureCancelledRef.current = false;

      const recorder = new MediaRecorder(stream);
      activeMediaRecorderRef.current = recorder;
      const chunks = [];

      recorder.ondataavailable = (ev) => {
        if (ev.data && ev.data.size > 0) chunks.push(ev.data);
      };

      const startTime = Date.now();
      let heardSpeech = false;
      let lastSpeechTime = Date.now();

      // Web Audio RMS silence detector (VAD) for hands-free auto-stop
      try {
        const AudioCtx = window.AudioContext || window.webkitAudioContext;
        if (AudioCtx) {
          const vadCtx = new AudioCtx();
          activeVadCtxRef.current = vadCtx;
          const source = vadCtx.createMediaStreamSource(stream);
          const analyser = vadCtx.createAnalyser();
          analyser.fftSize = 1024;
          source.connect(analyser);
          const samples = new Float32Array(analyser.fftSize);

          activeVadTimerRef.current = setInterval(() => {
            if (
              !activeMediaRecorderRef.current ||
              activeMediaRecorderRef.current.state !== "recording"
            ) {
              return;
            }
            analyser.getFloatTimeDomainData(samples);
            let sum = 0;
            for (let i = 0; i < samples.length; i += 1) {
              sum += samples[i] * samples[i];
            }
            const rms = Math.sqrt(sum / samples.length);
            const now = Date.now();
            if (rms >= SPEECH_THRESHOLD_RMS) {
              heardSpeech = true;
              lastSpeechTime = now;
            }

            const elapsed = now - startTime;
            const silenceDuration = now - lastSpeechTime;
            if (
              (heardSpeech && silenceDuration >= SILENCE_STOP_MS) ||
              (!heardSpeech && elapsed >= NO_SPEECH_TIMEOUT_MS) ||
              elapsed >= MAX_RECORD_MS
            ) {
              stopCommandCapture();
            }
          }, 100);
        }
      } catch {
        // Fallback: user can still stop manually with Alt+V or button click.
      }

      recorder.onstop = async () => {
        if (activeVadTimerRef.current) {
          clearInterval(activeVadTimerRef.current);
          activeVadTimerRef.current = null;
        }
        if (activeVadCtxRef.current) {
          activeVadCtxRef.current.close().catch(() => {});
          activeVadCtxRef.current = null;
        }
        stream.getTracks().forEach((t) => t.stop());
        if (activeStreamRef.current === stream) activeStreamRef.current = null;
        if (activeMediaRecorderRef.current === recorder) {
          activeMediaRecorderRef.current = null;
        }

        if (captureCancelledRef.current) {
          captureOptionsRef.current = null;
          setIdleOrStandby();
          return;
        }

        const audioBlob = new Blob(chunks, {
          type: recorder.mimeType || "audio/webm",
        });
        if (!audioBlob.size) {
          const opts = captureOptionsRef.current;
          captureOptionsRef.current = null;
          if (opts?.onNoSpeech) {
            opts.onNoSpeech();
          } else {
            setIdleOrStandby();
          }
          return;
        }

        setAssistantState("processing");
        setAnnounce("Transcribing your voice with Whisper...");

        const formData = new FormData();
        formData.append("file", audioBlob, "recording.webm");

        try {
          const res = await fetch(`${API_BASE}/api/stt`, {
            method: "POST",
            body: formData,
          });
          if (!res.ok) {
            const errData = await res.json().catch(() => null);
            throw new Error(errData?.detail || `STT returned ${res.status}`);
          }
          const data = await res.json();
          const transcript = (data.text || "").trim();
          const opts = captureOptionsRef.current;
          captureOptionsRef.current = null;
          if (transcript) {
            if (opts?.onTranscript) {
              await opts.onTranscript(transcript);
            } else {
              await processVoiceUtterance(transcript);
            }
          } else if (opts?.onNoSpeech) {
            opts.onNoSpeech();
          } else {
            const msg = "I did not hear anything. Please say Hey Vision again.";
            setAnnounce(msg);
            speakText(msg);
          }
        } catch (err) {
          captureOptionsRef.current = null;
          const msg =
            err?.message && !/failed to fetch/i.test(err.message)
              ? `Speech transcription failed: ${err.message}`
              : "Could not transcribe audio. Please try again.";
          setAnnounce(msg);
          playErrorTone();
          speakText(msg);
        }
      };

      recorder.start();
      setAssistantState("listening");
      setAnnounce("Vision is listening. Speak now.");
    } catch {
      const msg = "Microphone access was denied or unavailable.";
      setMicError(msg);
      setAnnounce(msg);
      playErrorTone();
      setIdleOrStandby();
    }
  }, [
    interruptAll,
    processVoiceUtterance,
    setAnnounce,
    setIdleOrStandby,
    speakText,
    startBrowserSingleCapture,
    stopCommandCapture,
  ]);

  const startWakeInterruptionCapture = useCallback(async () => {
    interruptAll();
    setMicError("");
    setAnnounce("I'm listening to you.");
    speakText("I'm listening to you.", () => {
      // Start a fresh recording only after the fixed local announcement ends.
      if (assistantStateRef.current === "listening") return;
      startCommandCapture();
    });
  }, [interruptAll, setAnnounce, speakText, startCommandCapture]);

  const enableHandsFree = useCallback(async () => {
    setMicError("");
    if (!wakeSupported) {
      const msg =
        "Hands-free wake word is not supported in this browser. Press Alt+V anytime to talk to Vision.";
      setMicError(msg);
      setAnnounce(msg);
      speakText(msg);
      return false;
    }

    if (navigator.mediaDevices?.getUserMedia) {
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        stream.getTracks().forEach((t) => t.stop());
      } catch {
        const msg =
          "Microphone permission is required for Hey Vision. Please allow access and try again.";
        setMicError(msg);
        setAnnounce(msg);
        playErrorTone();
        speakText(msg);
        return false;
      }
    }

    setHandsFreeEnabled(true);
    setAssistantState("standby");
    playAckTone();
    const msg = "Hey Vision is active. Say Hey Vision anytime, or press Alt+V.";
    setAnnounce(msg);
    speakText(msg);
    return true;
  }, [setAnnounce, speakText, wakeSupported]);

  const disableHandsFree = useCallback(() => {
    setHandsFreeEnabled(false);
    setAssistantState("idle");
    playStopTone();
    setAnnounce("Hey Vision hands-free mode turned off.");
  }, [setAnnounce]);

  const toggleHandsFree = useCallback(() => {
    if (handsFreeRef.current) {
      disableHandsFree();
    } else {
      enableHandsFree();
    }
  }, [disableHandsFree, enableHandsFree]);

  // Always-on wake listener ("Hey, Vision") while in standby
  useWakeWord({
    enabled: handsFreeEnabled || wakeWordArmed,
    paused:
      assistantState === "listening" ||
      assistantState === "processing" ||
      assistantState === "speaking",
    ignoreUntilRef: ignoreWakeUntilRef,
    onWakeOnly: () => {
      setWakeWordArmed(false);
      startWakeInterruptionCapture();
    },
    onInlineCommand: () => {
      setWakeWordArmed(false);
      startWakeInterruptionCapture();
    },
    onPermissionError: (errMsg) => {
      setWakeWordArmed(false);
      setHandsFreeEnabled(false);
      setAssistantState("idle");
      setMicError(errMsg);
      setAnnounce(errMsg);
    },
  });

  // Global keyboard shortcuts (F2, Alt+V, Ctrl+Space, Space outside inputs, Escape)
  useEffect(() => {
    function handleKeyDown(event) {
      const target = event.target;
      const tag = target?.tagName || "";
      const isTextControl =
        tag === "INPUT" ||
        tag === "TEXTAREA" ||
        tag === "SELECT" ||
        tag === "BUTTON" ||
        tag === "A" ||
        Boolean(target?.isContentEditable);

      if (event.key === "Escape") {
        interruptAll();
        playStopTone();
        setAnnounce("Silenced.");
        return;
      }

      if (event.key === "F2") {
        event.preventDefault();

        interruptAll();
        setMicError("");
        setWakeWordArmed(true);
        setAssistantState("standby");
        setAnnounce("Say Hey Vision when you are ready.");

        return;
      }

      if (
        (event.altKey && event.key.toLowerCase() === "v") ||
        (event.ctrlKey && event.code === "Space")
      ) {
        event.preventDefault();
        startCommandCapture();
        return;
      }

      if (event.code === "Space" && !event.ctrlKey && !event.altKey && !event.metaKey && !isTextControl) {
        event.preventDefault();
        startCommandCapture();
      }
    }

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [interruptAll, setAnnounce, startCommandCapture]);

  const value = useMemo(
    () => ({
      apiBase: API_BASE,
      voiceCapabilities,
      speechRate,
      setSpeechRate,
      assistantState,
      handsFreeEnabled,
      wakeSupported,
      micError,
      lastSpokenText,
      announceText,
      setAnnounce,
      speakText,
      speakSequence,
      enqueueSpeechSentence,
      cancelSpeech,
      repeatLastSpoken,
      interruptAll,
      registerInterrupter,
      registerActions,
      updateAppState,
      processVoiceUtterance,
      startCommandCapture,
      stopCommandCapture,
      enableHandsFree,
      disableHandsFree,
      toggleHandsFree,
    }),
    [
      voiceCapabilities,
      speechRate,
      setSpeechRate,
      assistantState,
      handsFreeEnabled,
      wakeSupported,
      micError,
      lastSpokenText,
      announceText,
      setAnnounce,
      speakText,
      speakSequence,
      enqueueSpeechSentence,
      cancelSpeech,
      repeatLastSpoken,
      interruptAll,
      registerInterrupter,
      registerActions,
      updateAppState,
      processVoiceUtterance,
      startCommandCapture,
      stopCommandCapture,
      enableHandsFree,
      disableHandsFree,
      toggleHandsFree,
    ]
  );

  return (
    <VoiceAssistantContext.Provider value={value}>
      <div className="sr-only" role="status" aria-live="polite" aria-atomic="true">
        {announceText}
      </div>
      {children}
    </VoiceAssistantContext.Provider>
  );
}

export function useVoiceAssistant() {
  const ctx = useContext(VoiceAssistantContext);
  if (!ctx) {
    throw new Error("useVoiceAssistant must be used inside VoiceAssistantProvider.");
  }
  return ctx;
}

/**
 * Registers page/component voice action handlers safely without stale closures,
 * and keeps the shared appState slice synchronized for the backend router.
 */
export function useVoiceActions(actionHandlers, appStateSlice) {
  const { registerActions, updateAppState } = useVoiceAssistant();
  const handlersRef = useRef(actionHandlers);
  handlersRef.current = actionHandlers;

  const actionKeys = Object.keys(actionHandlers || {}).sort().join("|");

  useEffect(() => {
    const keys = actionKeys ? actionKeys.split("|") : [];
    const wrapped = {};
    for (const key of keys) {
      wrapped[key] = (params) => handlersRef.current?.[key]?.(params);
    }
    return registerActions(wrapped);
  }, [actionKeys, registerActions]);

  const serializedState = JSON.stringify(appStateSlice || {});
  useEffect(() => {
    if (appStateSlice) {
      updateAppState(appStateSlice);
    }
  }, [serializedState, updateAppState]);
}
