import { useVoiceAssistant } from "../voice/VoiceAssistantContext.jsx";

const STATE_LABELS = {
  idle: "Ready (Alt+V)",
  standby: 'Say "Hey, Vision"',
  listening: "Listening...",
  processing: "Understanding...",
  speaking: "Speaking...",
};

export default function VisionBar({ compact = false }) {
  const {
    assistantState,
    handsFreeEnabled,
    wakeSupported,
    micError,
    toggleHandsFree,
    startCommandCapture,
    interruptAll,
  } = useVoiceAssistant();

  const statusText = STATE_LABELS[assistantState] || "Ready";
  const isListening = assistantState === "listening";
  const isBusy = assistantState === "processing" || assistantState === "speaking";

  return (
    <div
      className={`vision-bar${compact ? " is-compact" : ""}`}
      role="region"
      aria-label="Vision voice assistant controls"
    >
      <span
        className={`listen-pill is-${assistantState}${isListening ? " is-on" : ""}`}
        aria-live="off"
      >
        <span className="listen-dot" aria-hidden="true" />
        {statusText}
      </span>

      <button
        type="button"
        className={`vision-toggle-btn${handsFreeEnabled ? " is-active" : ""}`}
        aria-pressed={handsFreeEnabled}
        onClick={toggleHandsFree}
        disabled={!wakeSupported && !handsFreeEnabled}
        title={
          wakeSupported
            ? 'Toggle hands-free "Hey, Vision" wake listener'
            : "Hands-free wake word requires Chrome or Edge; use Alt+V instead"
        }
      >
        {handsFreeEnabled ? '"Hey, Vision" On' : 'Enable "Hey, Vision"'}
      </button>

      <button
        type="button"
        className={`vision-talk-btn${isListening ? " is-listening" : ""}`}
        onClick={startCommandCapture}
        aria-label={
          isListening
            ? "Stop listening to Vision (Alt+V)"
            : "Talk to Vision now (Alt+V)"
        }
        title="Talk to Vision (Alt+V)"
      >
        {isListening ? "Stop Mic" : "Talk (Alt+V)"}
      </button>

      {isBusy ? (
        <button
          type="button"
          className="vision-stop-btn"
          onClick={interruptAll}
          aria-label="Silence Vision (Escape)"
          title="Stop speaking (Escape)"
        >
          Stop (Esc)
        </button>
      ) : null}

      {micError && !compact ? (
        <span className="vision-mic-error" role="alert">
          {micError}
        </span>
      ) : null}
    </div>
  );
}
