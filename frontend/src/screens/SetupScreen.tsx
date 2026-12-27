import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { ShieldCheck } from "lucide-react";
import type { InterviewConfig, InterviewType, Language } from "../api/types";
import { Alert, Brand, Button, TYPE_LABELS } from "../components/ui";

type TextField =
  | "company_name"
  | "company_description"
  | "job_description"
  | "resume";

const REQUIRED: Record<TextField, string> = {
  company_name: "Enter the company name.",
  company_description: "Describe the company in a sentence or two.",
  job_description: "Paste the job description.",
  resume: "Paste your resume, or a short summary of your experience.",
};

const TEXT_FIELDS = Object.keys(REQUIRED) as TextField[];

const LANGUAGES: Record<Language, string> = { en: "English", he: "Hebrew" };

const EMPTY: InterviewConfig = {
  company_name: "",
  company_description: "",
  job_description: "",
  resume: "",
  language: "en",
  interview_type: "mixed",
  number_of_questions: 10,
};

interface Props {
  error: string | null;
  invalidFields: string[];
  hidden: boolean;
  onStart: (config: InterviewConfig) => void;
}

export function SetupScreen({ error, invalidFields, hidden, onStart }: Props) {
  const [config, setConfig] = useState(EMPTY);
  const [missing, setMissing] = useState<string[]>([]);

  useEffect(() => setMissing(invalidFields), [invalidFields]);

  function update(changes: Partial<InterviewConfig>) {
    setConfig((current) => ({ ...current, ...changes }));
    setMissing((current) => current.filter((name) => !(name in changes)));
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    const empty = TEXT_FIELDS.filter((name) => !config[name].trim());
    setMissing(empty);

    if (empty.length > 0) document.getElementById(empty[0])?.focus();
    else onStart(config);
  }

  function textField(
    name: TextField,
    label: string,
    placeholder: string,
    rows: number,
    hint?: string,
  ) {
    const invalid = missing.includes(name);
    const described = [hint && `${name}-hint`, invalid && `${name}-error`]
      .filter(Boolean)
      .join(" ");
    const shared = {
      id: name,
      value: config[name],
      placeholder,
      dir: "auto" as const, // Follows the language that is typed.
      "aria-required": true,
      "aria-invalid": invalid,
      "aria-describedby": described || undefined,
      onChange: (event: { target: { value: string } }) =>
        update({ [name]: event.target.value }),
    };

    return (
      <div className="field">
        <label htmlFor={name}>{label}</label>
        {hint && (
          <p id={`${name}-hint`} className="hint">
            {hint}
          </p>
        )}
        {rows === 1 ? (
          <input type="text" autoComplete="off" {...shared} />
        ) : (
          <textarea rows={rows} {...shared} />
        )}
        {invalid && (
          <p id={`${name}-error`} className="field-error">
            {REQUIRED[name]}
          </p>
        )}
      </div>
    );
  }

  return (
    <div className="setup" hidden={hidden}>
      <header className="setup-intro">
        <Brand />
        <h1>Practice the interview before the interview.</h1>
        <p className="lead">
          Answer realistic questions written for the role you want, then get
          private feedback on every answer.
        </p>
        <ol className="steps">
          <li>
            <strong>The interviewer prepares.</strong> It writes questions from
            the job description and your resume.
          </li>
          <li>
            <strong>You answer, one question at a time.</strong> Some answers
            lead to a follow-up. You can skip any question.
          </li>
          <li>
            <strong>Your coach reports back.</strong> Feedback stays private and
            appears only when the interview is over. There are no scores.
          </li>
        </ol>
        <aside className="privacy">
          <ShieldCheck size={20} aria-hidden="true" />
          <div>
            <h2>Use fictional or redacted details</h2>
            <p>
              This is a local test version. The details you enter and your
              answers are sent to Google Gemini for processing. Your resume is
              used only to personalize the questions.
            </p>
            <p>
              Nothing is saved to a database. The interview stays in the server's
              memory until you delete it or the server stops.
            </p>
          </div>
        </aside>
      </header>

      <main>
        <form className="setup-form" onSubmit={handleSubmit} noValidate>
          <Group title="The role">
            {textField("company_name", "Company name", "Bluefern Logistics", 1)}
            {textField(
              "company_description",
              "Company description",
              "What the company does, and for whom",
              3,
            )}
            {textField(
              "job_description",
              "Job description",
              "Paste the responsibilities and requirements from the job post",
              7,
            )}
          </Group>

          <Group title="You">
            {textField(
              "resume",
              "Resume",
              "Experience, projects, skills and education",
              7,
              "Paste it as text. Leave out your phone number, address and other contact details.",
            )}
          </Group>

          <Group title="The interview">
            <Choice
              legend="Interview type"
              name="interview_type"
              options={TYPE_LABELS}
              value={config.interview_type}
              onChange={(value) => update({ interview_type: value as InterviewType })}
            />
            <Choice
              legend="Interview language"
              name="language"
              options={LANGUAGES}
              value={config.language}
              onChange={(value) => update({ language: value as Language })}
            />
            <div className="field">
              <div className="range-label">
                <label htmlFor="number_of_questions">Number of questions</label>
                <output htmlFor="number_of_questions">
                  {config.number_of_questions}
                </output>
              </div>
              <input
                id="number_of_questions"
                type="range"
                min={10}
                max={25}
                value={config.number_of_questions}
                aria-describedby="questions-hint"
                onChange={(event) =>
                  update({ number_of_questions: Number(event.target.value) })
                }
              />
              <p id="questions-hint" className="hint">
                Between 10 and 25. Follow-up questions are extra.
              </p>
            </div>
          </Group>

          {error && <Alert title={error} />}

          <Button type="submit" variant="primary" className="button-large">
            Start interview
          </Button>
        </form>
      </main>
    </div>
  );
}

function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="group">
      <h2>{title}</h2>
      {children}
    </section>
  );
}

function Choice({
  legend,
  name,
  options,
  value,
  onChange,
}: {
  legend: string;
  name: string;
  options: Record<string, string>;
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <fieldset className="field choice">
      <legend>{legend}</legend>
      <div className="choice-options">
        {Object.entries(options).map(([key, label]) => (
          <label key={key}>
            <input
              type="radio"
              name={name}
              value={key}
              checked={value === key}
              onChange={() => onChange(key)}
            />
            <span>{label}</span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}
