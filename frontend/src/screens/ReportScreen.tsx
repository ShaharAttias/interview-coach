import { useCallback, useEffect, useState, type ReactNode } from "react";
import { ChevronDown, Info } from "lucide-react";
import { api, ApiError } from "../api/client";
import type {
  Feedback,
  FeedbackReport,
  KnowledgeGapNote,
  Language,
  Note,
  QuestionFeedback,
  VerifiedQuote,
} from "../api/types";
import { DeleteDialog } from "../components/DeleteDialog";
import { Brand, Button, Content, MessagePage, TYPE_LABELS } from "../components/ui";
import type { Interview } from "../hooks/useInterview";

const SECTIONS = {
  practice: "What to practice next",
  strengths: "Strengths",
  mistakes: "Mistakes to correct",
  unclear: "Possibly unclear",
  communication: "How you explained it",
  experience: "Your experience",
  explanations: "Suggested explanations",
  questions: "Question by question",
};

type SectionId = keyof typeof SECTIONS;

const STATUS_LABELS = {
  analyzed: null,
  not_analyzed: "Not analyzed",
  skipped: "Skipped",
};

export function ReportScreen({ interview }: { interview: Interview }) {
  const sessionId = interview.session?.sessionId;
  const { markMissing } = interview;
  const [report, setReport] = useState<FeedbackReport | null>(null);
  const [failed, setFailed] = useState(false);
  const [dialog, setDialog] = useState<"new" | "delete" | null>(null);

  const load = useCallback(async () => {
    if (!sessionId) return;
    setFailed(false);
    try {
      setReport(await api.report(sessionId));
    } catch (error) {
      if (error instanceof ApiError && error.code === "session_not_found") {
        markMissing();
      } else {
        setFailed(true);
      }
    }
  }, [sessionId, markMissing]);

  useEffect(() => {
    window.scrollTo({ top: 0 });
    void load();
  }, [load]);

  if (failed) {
    return (
      <MessagePage title="Your report couldn't be loaded">
        <p>The interview is finished and your answers are saved on the server.</p>
        <Button variant="primary" onClick={load}>
          Load report again
        </Button>
      </MessagePage>
    );
  }

  if (!report) return <MessagePage title="Putting your report together" busy />;

  const { summary, language } = report;

  return (
    <div className="report">
      <header className="report-bar">
        <Brand />
        <div>
          <Button variant="quiet" onClick={() => setDialog("delete")}>
            Delete this interview
          </Button>
          <Button variant="primary" onClick={() => setDialog("new")}>
            Start new interview
          </Button>
        </div>
      </header>

      <main>
        <div className="report-heading">
          <h1>Your coaching report</h1>
          <p className="lead">
            {TYPE_LABELS[report.interview_type]} interview for{" "}
            <bdi>{report.company_name}</bdi>
          </p>
          <Statistics report={report} />
          <aside className="notice">
            <Info size={20} aria-hidden="true" />
            <div>
              <p>
                <strong>AI feedback can be wrong.</strong> Check it against what
                you know and what you have actually done before you use it.
              </p>
              <Content language={language}>
                <p>{report.notice}</p>
              </Content>
            </div>
          </aside>
        </div>

        <div className="report-body">
          <nav aria-label="Report sections">
            <ul>
              {Object.entries(SECTIONS).map(([id, title]) => (
                <li key={id}>
                  <a href={`#${id}`}>{title}</a>
                </li>
              ))}
            </ul>
          </nav>

          <div className="report-sections">
            <Section id="practice" empty="There's nothing specific to practice from this interview." count={report.recommendations.length}>
              <Content language={language}>
                <ul className="recommendations">
                  {report.recommendations.map((text) => (
                    <li key={text}>{text}</li>
                  ))}
                </ul>
              </Content>
            </Section>

            <Section id="strengths" empty="No specific strengths were noted." count={summary.strengths.length}>
              <Notes notes={summary.strengths} language={language} linked />
            </Section>

            <Section
              id="mistakes"
              intro="Something in these answers was incorrect."
              empty="No clear mistakes were found."
              count={summary.demonstrated_knowledge_gaps.length}
            >
              <Gaps gaps={summary.demonstrated_knowledge_gaps} kind="mistake" language={language} linked />
            </Section>

            <Section
              id="unclear"
              intro="These points were missing or unclear. That doesn't mean you don't know them."
              empty="Nothing was marked as unclear."
              count={summary.possible_knowledge_gaps.length}
            >
              <Gaps gaps={summary.possible_knowledge_gaps} kind="unclear" language={language} linked />
            </Section>

            <Section id="communication" empty="No suggestions about how you explained things." count={summary.communication_feedback.length}>
              <Notes notes={summary.communication_feedback} language={language} linked />
            </Section>

            <Section
              id="experience"
              intro="Your own words, exactly as you wrote them, and the details that would make them stronger. Only you can fill these in."
              empty="No personal experience was found in your answers."
              count={summary.verified_quotes.length}
            >
              <Quotes quotes={summary.verified_quotes} language={language} linked />
            </Section>

            <Section
              id="explanations"
              intro="General knowledge written by AI. It doesn't describe anything you did."
              empty="There are no suggested explanations."
              count={summary.suggested_explanations.length}
            >
              <Notes notes={summary.suggested_explanations} language={language} linked />
            </Section>

            <Section id="questions" empty="" count={report.questions.length}>
              {report.questions.map((item) => (
                <QuestionReview key={item.label} item={item} language={language} />
              ))}
            </Section>
          </div>
        </div>
      </main>

      {dialog && (
        <DeleteDialog
          title={dialog === "new" ? "Start a new interview?" : "Delete this interview?"}
          message="This report and your answers will be deleted. They can't be recovered."
          confirmLabel={dialog === "new" ? "Delete and start new" : "Delete interview"}
          onDelete={interview.deleteAndLeave}
          onLeave={interview.leave}
          onCancel={() => setDialog(null)}
        />
      )}
    </div>
  );
}

function Statistics({ report: { statistics } }: { report: FeedbackReport }) {
  const items = [
    ["Original questions", statistics.total_questions],
    ["Answered", statistics.answered_questions],
    ["Skipped", statistics.skipped_questions],
    ["Follow-ups asked", statistics.follow_ups_asked],
    ["Follow-ups answered", statistics.follow_ups_answered],
    ["Answers not analyzed", statistics.answers_not_analyzed],
  ] as const;

  return (
    <dl className="statistics">
      {items.map(([label, value]) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}

function Section({
  id,
  intro,
  empty,
  count,
  children,
}: {
  id: SectionId;
  intro?: string;
  empty: string;
  count: number;
  children: ReactNode;
}) {
  return (
    <section id={id} aria-labelledby={`${id}-title`}>
      <h2 id={`${id}-title`}>{SECTIONS[id]}</h2>
      {count === 0 ? (
        <p className="empty">{empty}</p>
      ) : (
        <>
          {intro && <p className="intro">{intro}</p>}
          {children}
        </>
      )}
    </section>
  );
}

/** Opens the matching question in the question-by-question section. */
function QuestionLink({ label }: { label: string }) {
  function open() {
    const target = document.getElementById(`question-${label}`);
    if (!(target instanceof HTMLDetailsElement)) return;
    target.open = true;
    target.scrollIntoView();
    target.querySelector("summary")?.focus({ preventScroll: true });
  }

  return (
    <button type="button" className="question-link" dir="ltr" onClick={open}>
      Question {label}
    </button>
  );
}

interface ListProps {
  language: Language;
  linked?: boolean;
}

function Notes({ notes, language, linked }: ListProps & { notes: Note[] }) {
  return (
    <Content language={language}>
      <ul className="notes">
        {notes.map((note, index) => (
          <li key={index}>
            <p>{note.text}</p>
            {linked && <QuestionLink label={note.question_label} />}
          </li>
        ))}
      </ul>
    </Content>
  );
}

function Gaps({
  gaps,
  kind,
  language,
  linked,
}: ListProps & { gaps: KnowledgeGapNote[]; kind: "mistake" | "unclear" }) {
  return (
    <Content language={language}>
      <ul className="notes">
        {gaps.map((gap, index) => (
          <li key={index} className={`gap gap-${kind}`}>
            <h4>{gap.topic}</h4>
            <p>{gap.explanation}</p>
            {linked && <QuestionLink label={gap.question_label} />}
          </li>
        ))}
      </ul>
    </Content>
  );
}

function Quotes({ quotes, language, linked }: ListProps & { quotes: VerifiedQuote[] }) {
  return (
    <Content language={language}>
      <ul className="notes">
        {quotes.map((item, index) => (
          <li key={index}>
            <blockquote className="spoken" dir="auto">
              {item.quote}
            </blockquote>
            {item.missing_details.length > 0 && (
              <ul className="missing">
                {item.missing_details.map((detail) => (
                  <li key={detail.category}>{detail.text}</li>
                ))}
              </ul>
            )}
            {linked && <QuestionLink label={item.question_label} />}
          </li>
        ))}
      </ul>
    </Content>
  );
}

function QuestionReview({ item, language }: { item: QuestionFeedback; language: Language }) {
  const status = STATUS_LABELS[item.status];

  return (
    <details id={`question-${item.label}`} className="review">
      <summary>
        <span className="review-label">
          {item.question.is_follow_up ? "Follow-up" : "Question"} {item.label}
          {status && <span className={`tag tag-${item.status}`}>{status}</span>}
        </span>
        <Content language={language} className="review-question spoken">
          {item.question.text}
        </Content>
        <ChevronDown size={20} aria-hidden="true" />
      </summary>
      <div className="review-body">
        {item.answer !== null && (
          <Part title="Your answer">
            <Content language={language}>
              <p className="review-answer spoken" dir="auto">
                {item.answer}
              </p>
            </Content>
          </Part>
        )}
        {item.status === "skipped" && <p>You skipped this question.</p>}
        {item.status === "not_analyzed" && (
          <p>This answer couldn't be analyzed, so there's no feedback for it.</p>
        )}
        {item.feedback && <ReviewFeedback feedback={item.feedback} language={language} />}
      </div>
    </details>
  );
}

function ReviewFeedback({ feedback, language }: { feedback: Feedback; language: Language }) {
  const { strengths, communication_feedback, verified_quotes, suggested_explanations } = feedback;
  const mistakes = feedback.demonstrated_knowledge_gaps;
  const unclear = feedback.possible_knowledge_gaps;

  return (
    <>
      {strengths.length > 0 && (
        <Part title={SECTIONS.strengths}>
          <Notes notes={strengths} language={language} />
        </Part>
      )}
      {mistakes.length > 0 && (
        <Part title={SECTIONS.mistakes}>
          <Gaps gaps={mistakes} kind="mistake" language={language} />
        </Part>
      )}
      {unclear.length > 0 && (
        <Part title={SECTIONS.unclear}>
          <Gaps gaps={unclear} kind="unclear" language={language} />
        </Part>
      )}
      {communication_feedback.length > 0 && (
        <Part title={SECTIONS.communication}>
          <Notes notes={communication_feedback} language={language} />
        </Part>
      )}
      {verified_quotes.length > 0 && (
        <Part title={SECTIONS.experience}>
          <Quotes quotes={verified_quotes} language={language} />
        </Part>
      )}
      {suggested_explanations.length > 0 && (
        <Part title="Suggested explanation (general, not your experience)">
          <Notes notes={suggested_explanations} language={language} />
        </Part>
      )}
    </>
  );
}

function Part({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="part">
      <h3>{title}</h3>
      {children}
    </div>
  );
}
