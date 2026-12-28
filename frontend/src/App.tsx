import { Button, MessagePage } from "./components/ui";
import { useInterview } from "./hooks/useInterview";
import { InterviewScreen } from "./screens/InterviewScreen";
import { ReportScreen } from "./screens/ReportScreen";
import { SetupScreen } from "./screens/SetupScreen";

export function App() {
  const interview = useInterview();
  const { phase, view } = interview;

  if (phase === "missing") {
    return (
      <MessagePage title="This interview is no longer available">
        <p>
          It was deleted, it expired, or the server restarted. Interviews are kept
          only in the server's memory, so it can't be recovered.
        </p>
        <Button variant="primary" onClick={interview.leave}>
          Set up a new interview
        </Button>
      </MessagePage>
    );
  }

  if (phase === "restoring") {
    if (!interview.disconnected) return <MessagePage title="Opening your interview" busy />;

    return (
      <MessagePage title="The server can't be reached">
        <p>Your interview may still be there. Wait a moment, then reconnect.</p>
        <Button variant="primary" onClick={interview.reconnect}>
          Reconnect
        </Button>
        <Button onClick={interview.leave}>Set up a new interview</Button>
      </MessagePage>
    );
  }

  if (phase === "interview" && view) {
    return view.is_completed ? (
      <ReportScreen interview={interview} />
    ) : (
      <InterviewScreen interview={interview} />
    );
  }

  return (
    <>
      {phase === "creating" && (
        <MessagePage title="Writing your interview questions" busy>
          <p>
            The interviewer is reading the job description and your resume. This
            usually takes a few seconds, and can take over a minute when the AI
            service is busy.
          </p>
        </MessagePage>
      )}
      {/* Stays mounted while creating, so a failure does not clear the form. */}
      <SetupScreen
        hidden={phase === "creating"}
        error={interview.error}
        invalidFields={interview.invalidFields}
        onStart={interview.create}
      />
    </>
  );
}
