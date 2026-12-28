import { Mic, MicOff, Square } from "lucide-react";
import type { Language } from "../api/types";
import type { SpeechInput, SpeechStatus } from "../hooks/useSpeechInput";
import { Button, Content, Spinner } from "./ui";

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
  speech: SpeechInput;
  onChange: (value: string) => void;
}

/** The answer box, with the microphone as part of it. */
export function AnswerInput({ language, value, locked, speech, onChange }: Props) {
  const { status, interim, isActive } = speech;
  const listening = status === "listening";

  return (
    <div className="answer">
      <label htmlFor="answer">Your answer</label>
      <div className={`answer-panel ${listening ? "is-listening" : ""}`}>
        <textarea
          id="answer"
          className="spoken"
          rows={6}
          lang={language}
          dir={language === "he" ? "rtl" : "ltr"}
          maxLength={MAX_ANSWER_LENGTH}
          value={value}
          readOnly={locked}
          placeholder={locked ? "" : "Answer as you would out loud"}
          onChange={(event) => onChange(event.target.value)}
        />

        {interim && (
          <Content language={language} className="interim spoken">
            {interim}
          </Content>
        )}

        {!locked && (
          <div className="speech">
            {status === "unavailable" ? (
              <MicOff size={20} aria-hidden="true" />
            ) : (
              <Button
                className="mic"
                onClick={isActive ? speech.stop : speech.start}
                disabled={status === "processing"}
              >
                {status === "processing" ? (
                  <Spinner />
                ) : isActive ? (
                  <Square size={16} fill="currentColor" aria-hidden="true" />
                ) : (
                  <Mic size={20} aria-hidden="true" />
                )}
                {isActive ? "Stop speaking" : "Start speaking"}
              </Button>
            )}
            <p
              role="status"
              className={PROBLEMS.includes(status) ? "speech-problem" : undefined}
            >
              {listening && <span className="listening-dot" aria-hidden="true" />}
              {STATUS_TEXT[status]}
            </p>
          </div>
        )}
      </div>

      {!locked && status !== "unavailable" && (
        <p className="hint">
          Review your transcript before submitting, especially technical terms.
          Your browser turns speech into text, and may send the audio to an
          external service to do it. InterviewCoach receives only the text.
        </p>
      )}
    </div>
  );
}
