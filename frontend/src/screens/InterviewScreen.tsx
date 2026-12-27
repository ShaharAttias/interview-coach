import { useEffect, useRef, useState, type FormEvent } from "react";
import { CornerDownRight, LogOut } from "lucide-react";
import { DeleteDialog } from "../components/DeleteDialog";
import { Alert, Brand, Button, Content, Spinner, TYPE_LABELS } from "../components/ui";
import type { Interview, Pending } from "../hooks/useInterview";

const MAX_ANSWER_LENGTH = 20000; // The backend's limit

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

  if (!view || !question || !session) return null;

  const failed = view.recovery_available && !pending;
  const working = pending !== null || interview.isProcessing;
  // While the server has the answer, it can no longer be changed.
  const locked = working || failed || disconnected;
  const number = view.completed_questions + 1;

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (draft.trim() && !locked) interview.submitAnswer();
  }

  return (
    <div className="interview">
      <header className="interview-bar">
        <Brand />
        <p>
          <strong dir="auto">{session.companyName}</strong>
          <span>{TYPE_LABELS[session.interviewType]} interview</span>
        </p>
        <Button variant="quiet" onClick={() => setExiting(true)}>
          <LogOut size={17} aria-hidden="true" />
          Exit interview
        </Button>
      </header>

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
          {Array.from({ length: view.total_questions }, (_, index) => (
            <span
              key={index}
              className={
                index < view.completed_questions
                  ? "done"
                  : index === view.completed_questions
                    ? "current"
                    : undefined
              }
            />
          ))}
        </div>
      </div>

      <main className="interview-main">
        {question.is_follow_up && (
          <p className="follow-up">
            <CornerDownRight size={17} aria-hidden="true" />
            Follow-up to question {number}
          </p>
        )}
        <Content language={view.language}>
          <h1 ref={heading} tabIndex={-1} className="question spoken">
            {question.text}
          </h1>
        </Content>

        <form onSubmit={handleSubmit}>
          {/* After a reload a saved answer is only on the server. */}
          {(!locked || draft) && (
            <>
              <label htmlFor="answer">Your answer</label>
              <textarea
                id="answer"
                className="spoken"
                rows={6}
                lang={view.language}
                dir={view.language === "he" ? "rtl" : "ltr"}
                maxLength={MAX_ANSWER_LENGTH}
                value={draft}
                readOnly={locked}
                placeholder={locked ? "" : "Answer as you would out loud"}
                onChange={(event) => interview.setDraft(event.target.value)}
              />
            </>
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
            {/* Future microphone controls belong here, before the buttons. */}
            <div className="answer-tools" role="status">
              {working && (
                <>
                  <Spinner />
                  {pending
                    ? PROGRESS_TEXT[pending]
                    : "Your answer is saved. Preparing what comes next."}
                </>
              )}
            </div>
            {!failed && !disconnected && (
              <>
                <Button onClick={interview.skipQuestion} disabled={locked}>
                  Skip question
                </Button>
                <Button
                  type="submit"
                  variant="primary"
                  disabled={locked || !draft.trim()}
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
