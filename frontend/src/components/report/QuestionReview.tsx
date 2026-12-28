import { ChevronDown, CornerDownRight } from "lucide-react";
import type { ReactNode } from "react";
import type { AnswerReview, Language, QuestionGroup } from "../../api/types";
import { Content, directionOf } from "../ui";
import { ConcernItem, Quote } from "./ConcernItem";

/** An original question and its follow-up, closed until someone opens it. */
export function QuestionReview({
  group,
  language,
}: {
  group: QuestionGroup;
  language: Language;
}) {
  const { original, follow_up, suggested_explanation } = group;

  return (
    <details id={`question-${original.label}`} className="review" dir={directionOf(language)}>
      <summary>
        <span className="review-number">{original.label}</span>
        <Content language={language} className="review-question">
          {original.question.text}
        </Content>
        <bdi className="review-state">{describeState(group)}</bdi>
        <ChevronDown size={20} aria-hidden="true" />
      </summary>

      <div className="review-body">
        <Answer answer={original} language={language} />

        {follow_up && (
          <section className="review-follow-up" id={`question-${follow_up.label}`}>
            <h3>
              <CornerDownRight size={18} className="flip-rtl" aria-hidden="true" />
              Follow-up
            </h3>
            <Content language={language} className="follow-up-question">
              {follow_up.question.text}
            </Content>
            <Answer answer={follow_up} language={language} />
          </section>
        )}

        {suggested_explanation && (
          <section className="explanation">
            <h3>A general explanation</h3>
            <p className="hint">
              <bdi>
                Written by AI to help you study. It doesn't describe anything you did.
              </bdi>
            </p>
            <Content language={language}>
              <p>{suggested_explanation}</p>
            </Content>
          </section>
        )}
      </div>
    </details>
  );
}

function describeState({ original, follow_up }: QuestionGroup): string {
  if (original.status === "skipped") return "Skipped";

  const answers = follow_up ? [original, follow_up] : [original];
  if (original.status === "not_analyzed") return "Not analyzed";

  const open = answers
    .flatMap((answer) => answer.concerns)
    .filter((concern) => concern.status !== "resolved").length;
  const state = open > 0 ? `${open} to work on` : "Nothing open";

  return follow_up?.status === "not_analyzed"
    ? `${state}, follow-up not analyzed`
    : state;
}

function Answer({ answer, language }: { answer: AnswerReview; language: Language }) {
  if (answer.status === "skipped") {
    return (
      <p className="empty">
        <bdi>You skipped this question.</bdi>
      </p>
    );
  }

  const open = answer.concerns.filter((concern) => concern.status !== "resolved");
  const resolved = answer.concerns.filter((concern) => concern.status === "resolved");

  return (
    <>
      <Part title="Your answer">
        <p className="review-answer" lang={language} dir="auto">
          {answer.answer}
        </p>
      </Part>

      {answer.status === "not_analyzed" && (
        <p className="empty">
          <bdi>This answer couldn't be analyzed, so there's no feedback for it.</bdi>
        </p>
      )}

      {answer.strengths.length > 0 && (
        <Part title="What worked">
          <TextList items={answer.strengths} language={language} />
        </Part>
      )}
      {open.length > 0 && (
        <Part title="To work on">
          <ul className="concerns">
            {open.map((concern, index) => (
              <ConcernItem key={index} concern={concern} language={language} />
            ))}
          </ul>
        </Part>
      )}
      {resolved.length > 0 && (
        <Part title="Already addressed">
          <ul className="concerns">
            {resolved.map((concern, index) => (
              <ConcernItem key={index} concern={concern} language={language} />
            ))}
          </ul>
        </Part>
      )}
      {answer.communication.length > 0 && (
        <Part title="How you explained it">
          <TextList items={answer.communication} language={language} />
        </Part>
      )}
      {answer.experience_quotes.length > 0 && (
        <Part title="Experience you mentioned">
          {answer.experience_quotes.map((quote) => (
            <Quote key={quote} text={quote} language={language} />
          ))}
        </Part>
      )}
    </>
  );
}

function TextList({ items, language }: { items: string[]; language: Language }) {
  return (
    <Content language={language}>
      <ul className="text-list">
        {items.map((text) => (
          <li key={text}>{text}</li>
        ))}
      </ul>
    </Content>
  );
}

function Part({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="part">
      <h4>{title}</h4>
      <div>{children}</div>
    </div>
  );
}
