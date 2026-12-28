import { useEffect, useRef, useState, type FormEvent } from "react";
import { AnswerInput, MAX_ANSWER_LENGTH } from "../components/AnswerInput";
import { DeleteDialog } from "../components/DeleteDialog";
import { Alert, Brand, Button, Content, Spinner, TYPE_LABELS } from "../components/ui";
import type { Interview, Pending } from "../hooks/useInterview";
import { useSpeechInput } from "../hooks/useSpeechInput";

const PROGRESS_TEXT: Record<Pending, string> = {
  answer: "Preparing what comes next. This can take a few seconds.",
  skip: "Moving to the next question.",
  resume: "Trying again. This can take a few seconds.",
  continue: "Moving to the next question.",
};

export function InterviewScreen({ interview }: { interview: Interview }) {
  const { view, session, draft, pending, error, disconnected } = interview;
  const [exiting, setExiting] = useState(false);
  const heading = useRef<HTMLHeadingElement>(null);
  const question = view?.current_question;
  const questionId = question?.id;

  // Take keyboard and screen reader users to each new question.
  useEffect(() => {
    heading.current?.focus({ preventScroll: true });
    window.scrollTo({ top: 0 });
  }, [questionId]);

  const failed = Boolean(view?.recovery_available) && !pending;
  const working = pending !== null || interview.isProcessing;
  // While the server has the answer, it can no longer be changed.
  const locked = working || failed || disconnected;

  const speech = useSpeechInput({
    language: view?.language ?? "en",
    questionId,
    enabled: !locked && !exiting,
    // Added after whatever is in the box now, so typed text is never replaced.
    onText: (text) =>
      interview.setDraft((current) => {
        const separator = current === "" || /\s$/.test(current) ? "" : " ";
        return `${current}${separator}${text}`.slice(0, MAX_ANSWER_LENGTH);
      }),
  });

  if (!view || !question || !session) return null;

  const number = view.completed_questions + 1;
  // Submitting while listening could cut off words that are not text yet.
  const canSubmit = draft.trim() !== "" && !locked && !speech.isActive;

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (canSubmit) interview.submitAnswer();
  }

  return (
    <div className="interview">
      <header className="masthead">
        <p className="masthead-start">
          <strong dir="auto">{session.companyName}</strong>
          <span>{TYPE_LABELS[session.interviewType]} interview</span>
        </p>
        <Brand />
        <Button variant="quiet" onClick={() => setExiting(true)}>
          Exit interview
        </Button>
      </header>

      <main>
        <div className="progress">
          <p id="progress-label">
            Question {number} of {view.total_questions}
          </p>
          <div
            className="progress-track"
            role="progressbar"
            aria-labelledby="progress-label"
            aria-valuemin={0}
            aria-valuemax={view.total_questions}
            aria-valuenow={view.completed_questions}
            aria-valuetext={`${view.completed_questions} of ${view.total_questions} questions finished`}
          >
            <span
              style={{
                width: `${(view.completed_questions / view.total_questions) * 100}%`,
              }}
            />
          </div>
        </div>

        <section className="current-question" aria-label="Current question">
          {question.is_follow_up && (
            <p className="follow-up-label">Follow-up to question {number}</p>
          )}
          <Content language={view.language}>
            <h1
              ref={heading}
              tabIndex={-1}
              className={`question ${question.text.length > 150 ? "question-long" : ""}`}
            >
              {question.text}
            </h1>
          </Content>
        </section>

        <form className="answer-form" onSubmit={handleSubmit}>
          {/* After a reload a saved answer is only on the server. */}
          {(!locked || draft) && (
            <AnswerInput
              language={view.language}
              value={draft}
              locked={locked}
              busy={working}
              speech={speech}
              onChange={interview.setDraft}
            />
          )}

          {error && !failed && !disconnected && <Alert title={error} />}

          {disconnected && !pending && (
            <Alert
              title="The connection to the server was lost"
              actions={
                <Button variant="primary" onClick={interview.reconnect}>
                  Reconnect
                </Button>
              }
            >
              <p>
                Reconnecting checks whether your answer was saved, so it isn't
                sent twice. Anything you typed is still here.
              </p>
            </Alert>
          )}

          {failed && !disconnected && (
            <Alert
              title={error ?? "Your answer is saved, but it couldn't be reviewed"}
              actions={
                <>
                  <Button variant="primary" onClick={interview.retryAnalysis}>
                    Retry analysis
                  </Button>
                  <Button onClick={interview.continueWithoutAnalysis}>
                    Continue without analysis
                  </Button>
                </>
              }
            >
              <p>
                You don't need to answer again. If you continue, this answer may
                appear in your report without feedback.
              </p>
            </Alert>
          )}

          <div className="answer-actions">
            <div className="answer-tools" role="status">
              {working && (
                <>
                  {!draft && <Spinner />}
                  {pending
                    ? PROGRESS_TEXT[pending]
                    : "Your answer is saved. Preparing what comes next."}
                </>
              )}
            </div>
            {!failed && !disconnected && (
              <>
                <Button variant="quiet" onClick={interview.skipQuestion} disabled={locked}>
                  Skip question
                </Button>
                <Button
                  type="submit"
                  variant="primary"
                  disabled={!canSubmit}
                >
                  Submit answer
                </Button>
              </>
            )}
          </div>
        </form>
      </main>

      {exiting && (
        <DeleteDialog
          title="Exit this interview?"
          message="Your answers will be deleted, and there will be no report."
          confirmLabel="Exit and delete"
          onDelete={interview.deleteAndLeave}
          onLeave={interview.leave}
          onCancel={() => setExiting(false)}
        />
      )}
    </div>
  );
}
