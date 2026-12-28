import { Check, CircleDashed, CircleHelp, X } from "lucide-react";
import type { ReactNode } from "react";
import type { Language, ReportConcern } from "../../api/types";
import { Content } from "../ui";

const KIND_LABELS: Record<ReportConcern["kind"], string> = {
  mistake: "Mistake to correct",
  unclear: "Unclear or incomplete",
  missing_detail: "Missing from your example",
};

const ICONS = { mistake: X, unclear: CircleHelp, missing_detail: CircleDashed };

function getLabel({ kind, status, clarification }: ReportConcern): string {
  if (status === "resolved") {
    return kind === "mistake"
      ? "Mistake, corrected in the follow-up"
      : "Addressed in the follow-up";
  }
  if (status === "partially_resolved") {
    return `${KIND_LABELS[kind]}, partly addressed in the follow-up`;
  }
  // The follow-up was analyzed and did not help.
  return clarification
    ? `${KIND_LABELS[kind]}, still open after the follow-up`
    : KIND_LABELS[kind];
}

/** One thing to improve. The icon and label carry the meaning, not only color. */
export function ConcernItem({
  concern,
  language,
  children,
}: {
  concern: ReportConcern;
  language: Language;
  children?: ReactNode;
}) {
  const { status, clarification } = concern;
  const resolved = status === "resolved";
  const Icon = resolved ? Check : ICONS[concern.kind];

  return (
    <li className={`concern concern-${resolved ? "resolved" : concern.kind}`}>
      <p className="concern-label">
        <Icon size={17} aria-hidden="true" />
        {getLabel(concern)}
      </p>
      <Content language={language}>
        <h4>{concern.topic}</h4>
        <p>{concern.text}</p>
      </Content>
      {concern.quote && (
        <Quote label="You said" text={concern.quote} language={language} />
      )}
      {clarification && status !== "unresolved" && (
        <div className="clarification">
          <span>After the follow-up</span>
          <Content language={language}>
            <p>{clarification.explanation}</p>
          </Content>
          {clarification.evidence && (
            <Quote text={clarification.evidence} language={language} />
          )}
        </div>
      )}
      {children}
    </li>
  );
}

/** The candidate's exact words. */
export function Quote({
  label,
  text,
  language,
}: {
  label?: string;
  text: string;
  language: Language;
}) {
  return (
    <div className="quote">
      {label && <span>{label}</span>}
      <blockquote lang={language} dir="auto">
        {text}
      </blockquote>
    </div>
  );
}
