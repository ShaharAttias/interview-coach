import { useCallback, useEffect, useState, type FormEvent, type ReactNode } from "react";
import { ACCESS_REQUIRED_EVENT, api, ApiError } from "../api/client";
import { Button, MessagePage } from "./ui";

type State = "checking" | "granted" | "locked" | "offline";

/**
 * Asks for the demo access code. The server decides whether one is needed (not in
 * local development) and checks it: this screen only collects it.
 */
export function AccessGate({ children }: { children: ReactNode }) {
  const [state, setState] = useState<State>("checking");
  // Keeps the app mounted when access ends, so typed text is not lost.
  const [opened, setOpened] = useState(false);

  const check = useCallback(async () => {
    try {
      const { granted } = await api.access();
      setState(granted ? "granted" : "locked");
      if (granted) setOpened(true);
    } catch {
      setState("offline");
    }
  }, []);

  useEffect(() => {
    void check();
    const lock = () => setState("locked");
    window.addEventListener(ACCESS_REQUIRED_EVENT, lock);
    return () => window.removeEventListener(ACCESS_REQUIRED_EVENT, lock);
  }, [check]);

  return (
    <>
      {state === "checking" && <MessagePage title="Opening InterviewCoach" busy />}
      {state === "offline" && (
        <MessagePage title="The server can't be reached">
          <p>It may still be starting. Wait a moment, then try again.</p>
          <Button variant="primary" onClick={check}>
            Try again
          </Button>
        </MessagePage>
      )}
      {state === "locked" && (
        <AccessForm
          onGranted={() => {
            setState("granted");
            setOpened(true);
          }}
        />
      )}
      {opened && <div hidden={state !== "granted"}>{children}</div>}
    </>
  );
}

function AccessForm({ onGranted }: { onGranted: () => void }) {
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (!code.trim() || busy) return;
    setBusy(true);
    setError(null);
    try {
      await api.enter(code);
      onGranted();
    } catch (failure) {
      setError(
        failure instanceof ApiError
          ? failure.message
          : "The server can't be reached. Try again in a moment.",
      );
      setBusy(false);
    }
  }

  return (
    <MessagePage title="Enter the demo">
      <form className="access-form" onSubmit={handleSubmit}>
        <div className="field">
          <label htmlFor="access-code">Access code</label>
          <input
            id="access-code"
            type="text"
            autoComplete="off"
            autoCapitalize="none"
            spellCheck={false}
            autoFocus
            value={code}
            aria-invalid={error !== null}
            aria-describedby={error ? "access-error" : undefined}
            onChange={(event) => setCode(event.target.value)}
          />
          {error && (
            <p id="access-error" className="field-error" role="alert">
              {error}
            </p>
          )}
        </div>
        <Button type="submit" variant="primary" disabled={!code.trim() || busy}>
          Continue
        </Button>
      </form>
    </MessagePage>
  );
}
