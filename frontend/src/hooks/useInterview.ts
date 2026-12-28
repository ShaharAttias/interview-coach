import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError, ConnectionError } from "../api/client";
import type {
  InterviewConfig,
  InterviewType,
  InterviewView,
} from "../api/types";

const STORAGE_KEY = "interview-coach-session";
const POLL_INTERVAL_MS = 2000;

/** What a page reload needs. It never includes the resume or any answers. */
interface SavedSession {
  sessionId: string;
  companyName: string;
  interviewType: InterviewType;
}

export type Phase = "restoring" | "setup" | "creating" | "interview" | "missing";
export type Pending = "answer" | "skip" | "resume" | "continue";

function readSaved(): SavedSession | null {
  try {
    return JSON.parse(sessionStorage.getItem(STORAGE_KEY) ?? "null");
  } catch {
    return null;
  }
}

/** The server's own explanation, for example that today's limit was reached. */
const limitMessage = (error: unknown) =>
  error instanceof ApiError && error.code === "limit_reached" ? error.message : null;

const isMissing = (error: unknown) =>
  error instanceof ApiError && error.code === "session_not_found";

/**
 * All interview state in one place.
 *
 * The server owns the interview. After any failure we ask it for the current
 * state instead of guessing, so an answer that was saved is never sent again.
 */
export function useInterview() {
  const [session, setSession] = useState<SavedSession | null>(readSaved);
  const [phase, setPhase] = useState<Phase>(session ? "restoring" : "setup");
  const [view, setView] = useState<InterviewView | null>(null);
  const [draft, setDraft] = useState("");
  const [pending, setPending] = useState<Pending | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [disconnected, setDisconnected] = useState(false);
  const [invalidFields, setInvalidFields] = useState<string[]>([]);

  // Results that arrive after the user left the interview are ignored.
  const activeId = useRef(session?.sessionId ?? null);
  const questionId = useRef<number | null>(null);
  // Blocks a second click before React has disabled the button.
  const busy = useRef(false);

  const applyView = useCallback((next: InterviewView) => {
    const nextId = next.current_question?.id ?? null;
    // The server moved on, so the text in the box belongs to an old question.
    if (questionId.current !== null && questionId.current !== nextId) setDraft("");
    questionId.current = nextId;
    setView(next);
    setDisconnected(false);
    setPhase("interview");
  }, []);

  /** Load the real state. Returns null if that was not possible. */
  const refresh = useCallback(
    async (id: string): Promise<InterviewView | null> => {
      try {
        const next = await api.get(id);
        if (activeId.current !== id) return null;
        applyView(next);
        return next;
      } catch (failure) {
        if (activeId.current !== id) return null;
        if (isMissing(failure)) setPhase("missing");
        else setDisconnected(true);
        return null;
      }
    },
    [applyView],
  );

  // Continue an interview after the page was reloaded.
  useEffect(() => {
    if (activeId.current) void refresh(activeId.current);
  }, [refresh]);

  // The server is still working, but no request of ours is waiting for it. This
  // happens after a reload or a lost connection.
  const isProcessing =
    (view?.status === "analyzing" || view?.status === "deciding") &&
    !view.recovery_available;

  useEffect(() => {
    if (!isProcessing || pending || disconnected || phase !== "interview") return;
    const timer = setInterval(() => {
      if (activeId.current) void refresh(activeId.current);
    }, POLL_INTERVAL_MS);
    return () => clearInterval(timer);
  }, [isProcessing, pending, disconnected, phase, refresh]);

  // Warn before a reload would lose typed text.
  const hasUnsavedText = draft.trim() !== "";
  useEffect(() => {
    if (!hasUnsavedText) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [hasUnsavedText]);

  async function create(config: InterviewConfig) {
    if (busy.current) return;
    busy.current = true;
    setPhase("creating");
    setError(null);
    setInvalidFields([]);

    try {
      const next = await api.create(config);
      const saved = {
        sessionId: next.session_id,
        companyName: config.company_name,
        interviewType: config.interview_type,
      };
      sessionStorage.setItem(STORAGE_KEY, JSON.stringify(saved));
      activeId.current = next.session_id;
      questionId.current = null;
      setSession(saved);
      setDraft("");
      applyView(next);
    } catch (failure) {
      setPhase("setup");
      if (failure instanceof ConnectionError) {
        setError(
          "The server can't be reached. Wait a moment, then start again.",
        );
      } else if (
        failure instanceof ApiError &&
        failure.code === "validation_error"
      ) {
        setInvalidFields(failure.invalidFields);
        setError("Some details need another look.");
      } else {
        setError(
          limitMessage(failure) ??
            "The interview questions couldn't be prepared. Your details are still here, so you can start again.",
        );
      }
    } finally {
      busy.current = false;
    }
  }

  async function run(
    action: Pending,
    call: (id: string, questionId: number) => Promise<InterviewView>,
  ) {
    const id = activeId.current;
    const question = questionId.current;
    if (busy.current || !id || question === null) return;

    busy.current = true;
    setPending(action);
    setError(null);

    try {
      const next = await call(id, question);
      if (activeId.current === id) applyView(next);
    } catch (failure) {
      if (activeId.current !== id) return;
      if (isMissing(failure)) {
        setPhase("missing");
        return;
      }

      const next = await refresh(id);

      // Same question, still waiting: the server never received this action.
      if (
        next?.status === "awaiting_answer" &&
        next.current_question?.id === question
      ) {
        setError(
          limitMessage(failure) ??
            (action === "answer"
              ? "Your answer wasn't received. It's still here, so you can submit it again."
              : "That didn't go through. Try again."),
        );
      } else if (next?.recovery_available && limitMessage(failure)) {
        setError(`Your answer is saved, but not reviewed. ${limitMessage(failure)}`);
      } else if (next?.recovery_available && action === "resume") {
        setError("The review failed again. You can retry or continue without it.");
      }
    } finally {
      busy.current = false;
      setPending(null);
    }
  }

  const markMissing = useCallback(() => setPhase("missing"), []);

  function leave() {
    sessionStorage.removeItem(STORAGE_KEY);
    activeId.current = null;
    questionId.current = null;
    setSession(null);
    setView(null);
    setDraft("");
    setError(null);
    setDisconnected(false);
    setPhase("setup");
  }

  /** Delete the session on the server, then leave. Throws if that fails. */
  async function deleteAndLeave() {
    if (activeId.current) {
      try {
        await api.delete(activeId.current);
      } catch (failure) {
        if (!isMissing(failure)) throw failure; // Already gone is fine.
      }
    }
    leave();
  }

  return {
    phase,
    session,
    view,
    draft,
    pending,
    error,
    disconnected,
    invalidFields,
    isProcessing,
    setDraft,
    create,
    submitAnswer: () => run("answer", (id, q) => api.answer(id, q, draft.trim())),
    skipQuestion: () => run("skip", api.skip),
    retryAnalysis: () => run("resume", api.resume),
    continueWithoutAnalysis: () => run("continue", api.continue),
    reconnect: () => activeId.current && refresh(activeId.current),
    markMissing,
    leave,
    deleteAndLeave,
  };
}

export type Interview = ReturnType<typeof useInterview>;
