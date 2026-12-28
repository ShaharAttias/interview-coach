import { useCallback, useEffect, useState, type ReactNode } from "react";
import { api, ApiError } from "../api/client";
import type { FeedbackReport } from "../api/types";
import { DeleteDialog } from "../components/DeleteDialog";
import { ConcernItem } from "../components/report/ConcernItem";
import { QuestionReview } from "../components/report/QuestionReview";
import {
  Brand,
  Button,
  Content,
  directionOf,
  MessagePage,
  TYPE_LABELS,
} from "../components/ui";
import type { Interview } from "../hooks/useInterview";

export function ReportScreen({ interview }: { interview: Interview }) {
  const sessionId = interview.session?.sessionId;
  const { markMissing } = interview;
  const [report, setReport] = useState<FeedbackReport | null>(null);
  const [failed, setFailed] = useState(false);
  const [startingNew, setStartingNew] = useState(false);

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

  const { language, strengths, priorities, communication, practice_plan } = report;
  const direction = directionOf(language);

  return (
    <div className="report">
      <header className="masthead">
        <Brand />
        <Button variant="primary" onClick={() => setStartingNew(true)}>
          Start new interview
        </Button>
      </header>

      <div className="report-heading">
        <h1>Your coaching report</h1>
        <p className="lead">
          {TYPE_LABELS[report.interview_type]} interview for{" "}
          <bdi>{report.company_name}</bdi>
        </p>
        <Overview report={report} />
      </div>

      <main>
        <aside className="notice">
          <p>
            <strong>AI feedback can be wrong.</strong> Check it against what you
            know and what you have actually done before you use it.
          </p>
          <Content language={language}>
            <p>{report.notice}</p>
          </Content>
        </aside>

        {strengths.length > 0 && (
          <Section id="strengths" title="What you did well">
            <ul className="insight-list" dir={direction}>
              {strengths.map((note) => (
                <li key={note.text}>
                  <Content language={language}>
                    <p>{note.text}</p>
                  </Content>
                  <QuestionLinks labels={[note.question_label]} />
                </li>
              ))}
            </ul>
          </Section>
        )}

        <Section id="priorities" title="What to work on first">
          {priorities.length === 0 ? (
            <p className="empty">
              {report.statistics.answered_questions === 0
                ? "No questions were answered, so there's nothing to review."
                : "The analyzed answers have no open points."}
            </p>
          ) : (
            <ul className="concerns" dir={direction}>
              {priorities.map((concern, index) => (
                <ConcernItem key={index} concern={concern} language={language}>
                  <QuestionLinks labels={[concern.question_label]} />
                </ConcernItem>
              ))}
            </ul>
          )}
          {report.more_priorities > 0 && (
            <p className="hint more">
              {report.more_priorities === 1
                ? "One more point appears"
                : `${report.more_priorities} more points appear`}{" "}
              in the question-by-question feedback below.
            </p>
          )}
        </Section>

        {communication.length > 0 && (
          <Section id="communication" title="How to explain it better">
            <ul className="insight-list" dir={direction}>
              {communication.map((note) => (
                <li key={note.text}>
                  <Content language={language}>
                    <p>{note.text}</p>
                  </Content>
                  <QuestionLinks labels={[note.question_label]} />
                </li>
              ))}
            </ul>
          </Section>
        )}

        {practice_plan.length > 0 && (
          <Section id="practice" title="Your practice plan">
            <ol className="practice-plan" dir={direction}>
              {practice_plan.map((item) => (
                <li key={item.text}>
                  <Content language={language}>
                    <p>{item.text}</p>
                  </Content>
                  <QuestionLinks labels={item.question_labels} />
                </li>
              ))}
            </ol>
          </Section>
        )}

        <Section id="questions" title="Question by question">
          {report.questions.map((group) => (
            <QuestionReview
              key={group.original.label}
              group={group}
              language={language}
            />
          ))}
        </Section>
      </main>

      {startingNew && (
        <DeleteDialog
          title="Start a new interview?"
          message="Starting a new interview will remove your current answers and feedback from the application's temporary memory."
          confirmLabel="Start new interview"
          confirmVariant="primary"
          onDelete={interview.deleteAndLeave}
          onLeave={interview.leave}
          onCancel={() => setStartingNew(false)}
        />
      )}
    </div>
  );
}

/** Facts about the session. There are no scores on purpose. */
function Overview({ report: { statistics } }: { report: FeedbackReport }) {
  const answers = statistics.answered_questions + statistics.follow_ups_answered;
  const items: [string, string][] = [
    [
      "Questions answered",
      `${statistics.answered_questions} of ${statistics.total_questions}`,
    ],
  ];

  if (statistics.follow_ups_asked > 0) {
    items.push([
      "Follow-ups answered",
      `${statistics.follow_ups_answered} of ${statistics.follow_ups_asked}`,
    ]);
  }
  if (statistics.skipped_questions > 0) {
    items.push(["Questions skipped", String(statistics.skipped_questions)]);
  }
  if (answers > 0) {
    items.push([
      "Answers analyzed",
      `${answers - statistics.answers_not_analyzed} of ${answers}`,
    ]);
  }

  return (
    <dl className="overview">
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
  title,
  children,
}: {
  id: string;
  title: string;
  children: ReactNode;
}) {
  return (
    <section id={id} className={`section-${id}`} aria-labelledby={`${id}-title`}>
      <h2 id={`${id}-title`}>{title}</h2>
      {children}
    </section>
  );
}

function openQuestion(label: string) {
  const target = document.getElementById(`question-${label}`);
  const details = target?.closest("details");
  if (!target || !details) return;
  details.open = true;
  target.scrollIntoView();
  details.querySelector("summary")?.focus({ preventScroll: true });
}

/** Links that open the matching questions. "2.1" is the follow-up to "2". */
function QuestionLinks({ labels }: { labels: string[] }) {
  return (
    <p className="question-links">
      {labels.map((label) => (
        <button key={label} type="button" onClick={() => openQuestion(label)}>
          {label.includes(".")
            ? `Question ${label.split(".")[0]}, follow-up`
            : `Question ${label}`}
        </button>
      ))}
    </p>
  );
}
