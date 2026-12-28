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
      {/* A voice. Same as the favicon. */}
      <svg viewBox="0 0 20 20" aria-hidden="true">
        <path d="M3 8v4M10 2.5v15M17 6.5v7" />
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

/** Direction for lists of feedback, so that marks and text are on one side. */
export const directionOf = (language: Language) => (language === "he" ? "rtl" : "ltr");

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
    <div className={className} lang={language} dir={directionOf(language)}>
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
