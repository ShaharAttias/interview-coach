import { useEffect, useRef, useState } from "react";
import { Alert, Button, Spinner } from "./ui";

interface Props {
  title: string;
  message: string;
  confirmLabel: string;
  confirmVariant?: "danger" | "primary";
  onDelete: () => Promise<void>;
  onLeave: () => void;
  onCancel: () => void;
}

/** Confirms leaving, and never claims that data was deleted when it was not. */
export function DeleteDialog({
  title,
  message,
  confirmLabel,
  confirmVariant = "danger",
  onDelete,
  onLeave,
  onCancel,
}: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [deleting, setDeleting] = useState(false);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    // A modal dialog keeps keyboard focus inside and closes with Escape.
    dialog.current?.showModal();
  }, []);

  async function confirm() {
    setDeleting(true);
    setFailed(false);
    try {
      await onDelete();
    } catch {
      setFailed(true);
      setDeleting(false);
    }
  }

  return (
    <dialog ref={dialog} className="dialog" aria-labelledby="dialog-title" onClose={onCancel}>
      <h2 id="dialog-title">{title}</h2>
      <p>{message}</p>
      {failed && (
        <Alert title="The interview couldn't be deleted">
          <p>
            It may still be in the server's memory. Try again, or leave now: unused
            interviews are deleted automatically.
          </p>
        </Alert>
      )}
      <div className="dialog-actions">
        <Button onClick={onCancel} disabled={deleting}>
          Cancel
        </Button>
        {failed && <Button onClick={onLeave}>Leave without deleting</Button>}
        <Button variant={confirmVariant} onClick={confirm} disabled={deleting}>
          {deleting && <Spinner />}
          {confirmLabel}
        </Button>
      </div>
    </dialog>
  );
}
