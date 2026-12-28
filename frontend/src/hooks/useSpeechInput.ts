import { useCallback, useEffect, useRef, useState } from "react";
import type { Language } from "../api/types";

/** The parts of the Web Speech API we use. TypeScript has no type for it. */
interface SpeechRecognition {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onstart: (() => void) | null;
  onresult: ((event: SpeechRecognitionEvent) => void) | null;
  onerror: ((event: SpeechRecognitionErrorEvent) => void) | null;
  onend: (() => void) | null;
  start(): void;
  /** Stop listening, but still deliver the last words. */
  stop(): void;
  /** Stop at once and drop everything. */
  abort(): void;
}

type SpeechRecognitionConstructor = new () => SpeechRecognition;

declare global {
  interface Window {
    SpeechRecognition?: SpeechRecognitionConstructor;
    webkitSpeechRecognition?: SpeechRecognitionConstructor;
  }
}

export type SpeechStatus =
  | "unavailable" // The browser has no speech recognition
  | "ready"
  | "starting" // The browser may be asking for permission
  | "listening"
  | "processing" // Stopped, waiting for the last words
  | "stopped"
  | "interrupted" // The browser stopped without being asked
  | "denied"
  | "no-speech"
  | "no-microphone"
  | "network"
  | "language-not-supported"
  | "service-blocked"
  | "failed";

const LOCALES: Record<Language, string> = { he: "he-IL", en: "en-US" };

const ERROR_STATUS: Record<string, SpeechStatus> = {
  "not-allowed": "denied",
  "service-not-allowed": "service-blocked",
  "no-speech": "no-speech",
  "audio-capture": "no-microphone",
  network: "network",
  "language-not-supported": "language-not-supported",
  aborted: "interrupted",
};

const STOP_TIMEOUT_MS = 5000;

const getSpeechRecognition = () =>
  window.SpeechRecognition ?? window.webkitSpeechRecognition;

/** One press of the microphone button. */
interface Session {
  recognition: SpeechRecognition;
  started: boolean;
  stopping: boolean;
  nextResult: number; // Results before this one were already added
  interim: string;
  timer?: ReturnType<typeof setTimeout>;
}

interface Options {
  language: Language;
  questionId: number | undefined;
  /** When this becomes false, listening stops and unfinished words are dropped. */
  enabled: boolean;
  /** Called with each new piece of finished text, exactly once. */
  onText: (text: string) => void;
}

/**
 * Turns speech into text with the browser's Web Speech API.
 *
 * Finished text goes to onText and becomes ordinary editable text. Words that
 * may still change are returned separately as `interim`, so they never overwrite
 * what the user typed.
 */
export function useSpeechInput({ language, questionId, enabled, onText }: Options) {
  const [status, setStatus] = useState<SpeechStatus>("ready");
  const [interim, setInterim] = useState("");
  const session = useRef<Session | null>(null);

  const latestOnText = useRef(onText);
  useEffect(() => {
    latestOnText.current = onText;
  });

  /** End the session. Late events are ignored, because nothing listens to them. */
  const close = useCallback((next: SpeechStatus) => {
    const current = session.current;
    session.current = null;

    if (current) {
      const { recognition } = current;
      clearTimeout(current.timer);
      recognition.onstart = null;
      recognition.onresult = null;
      recognition.onerror = null;
      recognition.onend = null;
      try {
        recognition.abort();
      } catch {
        // It had already ended.
      }
    }

    setInterim("");
    setStatus(next);
  }, []);

  /** End the session, but keep words the user saw that were never finalized. */
  const finish = useCallback(
    (next: SpeechStatus) => {
      const remaining = session.current?.interim;
      close(next);
      if (remaining) latestOnText.current(remaining);
    },
    [close],
  );

  // The cleanup runs when the question changes, when input is disabled (submit,
  // skip, exit) and when the screen closes.
  useEffect(() => {
    if (!enabled) return;
    return () => close("ready");
  }, [enabled, questionId, close]);

  function start() {
    const Recognition = getSpeechRecognition();
    if (!Recognition || !enabled || session.current) return;

    const recognition = new Recognition();
    const current: Session = {
      recognition,
      started: false,
      stopping: false,
      nextResult: 0,
      interim: "",
    };
    session.current = current;

    recognition.lang = LOCALES[language];
    recognition.interimResults = true;
    // Chrome on Android repeats earlier text in continuous mode. There, each
    // press of the button records one utterance instead.
    recognition.continuous = !/Android/i.test(navigator.userAgent);

    recognition.onstart = () => {
      current.started = true;
      setStatus("listening");
    };

    recognition.onresult = ({ results }) => {
      // `results` contains everything since the start, so add only new items.
      while (
        current.nextResult < results.length &&
        results[current.nextResult].isFinal
      ) {
        const text = results[current.nextResult][0].transcript.trim();
        current.nextResult += 1;
        if (text) latestOnText.current(text);
      }

      current.interim = Array.from(results)
        .slice(current.nextResult)
        .map((result) => result[0].transcript.trim())
        .join(" ")
        .trim();
      setInterim(current.interim);
    };

    recognition.onerror = ({ error }) => finish(ERROR_STATUS[error] ?? "failed");
    recognition.onend = () => finish(current.stopping ? "stopped" : "interrupted");

    setStatus("starting");
    try {
      recognition.start();
    } catch {
      finish("failed");
    }
  }

  function stop() {
    const current = session.current;
    if (!current || current.stopping) return;

    if (!current.started) {
      close("ready");
      return;
    }

    current.stopping = true;
    setStatus("processing");
    // Some browsers do not always report the end.
    current.timer = setTimeout(() => finish("stopped"), STOP_TIMEOUT_MS);
    current.recognition.stop();
  }

  return {
    status: getSpeechRecognition() ? status : ("unavailable" as const),
    /** The microphone is in use, or its last words are still on the way. */
    isActive:
      status === "starting" || status === "listening" || status === "processing",
    interim,
    start,
    stop,
  };
}

export type SpeechInput = ReturnType<typeof useSpeechInput>;
