import { Mic, MicOff, Square } from "lucide-react";
import type { Language } from "../api/types";
import type { SpeechInput, SpeechStatus } from "../hooks/useSpeechInput";
import { Content, directionOf, Spinner } from "./ui";

export const MAX_ANSWER_LENGTH = 20000; // The backend's limit

const STATUS_TEXT: Record<SpeechStatus, string> = {
  unavailable:
    "Speech recognition isn't available in this browser. Type your answer instead.",
  ready: "Speak your answer, or type it.",
  starting: "Starting. Allow microphone access if your browser asks.",
  listening: "Listening. Stop when you're ready to review and submit.",
  processing: "Finishing the transcription.",
  stopped: "Microphone off. Start again to add more.",
  interrupted: "Listening stopped. Start again to add more.",
  denied:
    "Microphone access is blocked. Allow it in your browser's site settings, or type your answer.",
  "no-speech": "No speech was heard. Try again, or type your answer.",
  "no-microphone": "No working microphone was found. Connect one, or type your answer.",
  network:
    "The browser's speech service couldn't be reached. Try again, or type your answer.",
  "language-not-supported":
    "This browser can't recognize speech in the interview language. Type your answer instead.",
  "service-blocked":
    "Speech recognition is turned off in this browser or device. Turn it on in its settings, or type your answer.",
  failed: "Speech recognition stopped working. Try again, or type your answer.",
};

const PROBLEMS: SpeechStatus[] = [
  "denied",
  "no-speech",
  "no-microphone",
  "network",
  "language-not-supported",
  "service-blocked",
  "failed",
];

interface Props {
  language: Language;
  value: string;
  locked: boolean;
  /** The answer was sent and the server is working on it. */
  busy: boolean;
  speech: SpeechInput;
  onChange: (value: string) => void;
}

/** The microphone, and the text it writes to. Typing always works as well. */
export function AnswerInput({
  language,
  value,
  locked,
  busy,
  speech,
  onChange,
}: Props) {
  const { status, interim, isActive } = speech;
  const listening = status === "listening";

  return (
    <div className="answer">
      {busy && (
        <div className="mic-busy" aria-hidden="true">
          <Spinner />
        </div>
      )}

      {!locked && (
        <div className="speech">
          {status !== "unavailable" && (
            <button
              type="button"
              className={`mic ${listening ? "is-listening" : ""}`}
              onClick={isActive ? speech.stop : speech.start}
              disabled={status === "processing"}
            >
              {status === "processing" ? (
                <Spinner />
              ) : isActive ? (
                <Square size={18} fill="currentColor" aria-hidden="true" />
              ) : (
                <Mic size={18} aria-hidden="true" />
              )}
              {isActive ? "Stop speaking" : "Start speaking"}
            </button>
          )}
          <p
            role="status"
            className={PROBLEMS.includes(status) ? "speech-problem" : undefined}
          >
            {status === "unavailable" && <MicOff size={18} aria-hidden="true" />}
            {STATUS_TEXT[status]}
          </p>
        </div>
      )}

      <div className="answer-text">
        <label htmlFor="answer" dir={directionOf(language)}>
          Your answer
        </label>
        <div className="answer-panel">
          <textarea
            id="answer"
            rows={4}
            lang={language}
            dir={directionOf(language)}
            maxLength={MAX_ANSWER_LENGTH}
            value={value}
            readOnly={locked}
            placeholder={locked ? "" : "Speak, or type your answer here"}
            onChange={(event) => onChange(event.target.value)}
          />
          {interim && (
            <Content language={language} className="interim">
              {interim}
            </Content>
          )}
        </div>
        {!locked && status !== "unavailable" && (
          <div className="hint">
            <p>
              <strong>
                Review your transcript before submitting, especially technical terms.
              </strong>
            </p>
            <p>
              Your browser turns speech into text, and may send the audio to an
              external service to do it. InterviewCoach receives only the text.
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
