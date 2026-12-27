import { AlertCircle, LoaderCircle } from "lucide-react";
import type { ButtonHTMLAttributes, ReactNode } from "react";
import type { InterviewType, Language } from "../api/types";

export const TYPE_LABELS: Record<InterviewType, string> = {
  technical: "Technical",
  behavioral: "Behavioral",
  mixed: "Mixed",
};

export function Brand() {
  return (
    <span className="brand">
      <svg viewBox="0 0 28 28" aria-hidden="true">
        <rect width="28" height="28" rx="7" />
        <path d="M7 10h11M10 18h11" />
      </svg>
      InterviewCoach
    </span>
  );
}

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: "primary" | "secondary" | "quiet" | "danger";
}

export function Button({ variant = "secondary", className = "", ...props }: ButtonProps) {
  return (
    <button type="button" className={`button button-${variant} ${className}`} {...props} />
  );
}

export function Spinner() {
  return <LoaderCircle className="spinner" size={18} aria-hidden="true" />;
}

/** A message that needs attention, with the actions that solve it. */
export function Alert({
  title,
  children,
  actions,
}: {
  title: string;
  children?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <div className="alert" role="alert">
      <AlertCircle size={20} aria-hidden="true" />
      <div>
        <p className="alert-title">{title}</p>
        {children}
        {actions && <div className="alert-actions">{actions}</div>}
      </div>
    </div>
  );
}

/** Text in the interview language, with the matching direction. */
export function Content({
  language,
  children,
  className,
}: {
  language: Language;
  children: ReactNode;
  className?: string;
}) {
  return (
    <div className={className} lang={language} dir={language === "he" ? "rtl" : "ltr"}>
      {children}
    </div>
  );
}

/** A full page with one message, for states without other content. */
export function MessagePage({
  title,
  children,
  busy = false,
}: {
  title: string;
  children?: ReactNode;
  busy?: boolean;
}) {
  return (
    <main className="message-page" aria-busy={busy}>
      <Brand />
      <div role="status">
        {busy && <Spinner />}
        <h1>{title}</h1>
      </div>
      {children}
    </main>
  );
}
