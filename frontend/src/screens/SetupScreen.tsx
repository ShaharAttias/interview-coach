import { useEffect, useState, type CSSProperties, type FormEvent } from "react";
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

/** The backend has the same limits. */
const MAX_LENGTH: Record<TextField, number> = {
  company_name: 200,
  company_description: 3000,
  job_description: 15000,
  resume: 20000,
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
  const [invalidNames, setInvalidNames] = useState<string[]>([]);

  useEffect(() => setInvalidNames(invalidFields), [invalidFields]);

  function update(changes: Partial<InterviewConfig>) {
    setConfig((current) => ({ ...current, ...changes }));
    setInvalidNames((current) => current.filter((name) => !(name in changes)));
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    const invalid = TEXT_FIELDS.filter((name) => {
      const { length } = config[name].trim();
      return length === 0 || length > MAX_LENGTH[name];
    });
    setInvalidNames(invalid);

    if (invalid.length > 0) document.getElementById(invalid[0])?.focus();
    else onStart(config);
  }

  function textField(
    name: TextField,
    label: string,
    placeholder: string,
    rows: number,
  ) {
    const invalid = invalidNames.includes(name);
    const shared = {
      id: name,
      value: config[name],
      placeholder,
      dir: "auto" as const, // Follows the language that is typed.
      "aria-required": true,
      "aria-invalid": invalid,
      "aria-describedby": invalid ? `${name}-error` : undefined,
      onChange: (event: { target: { value: string } }) =>
        update({ [name]: event.target.value }),
    };

    return (
      <div className="field">
        <label htmlFor={name}>{label}</label>
        {rows === 1 ? (
          <input type="text" autoComplete="off" {...shared} />
        ) : (
          <textarea
            rows={rows}
            style={{ "--rows": rows } as CSSProperties}
            {...shared}
          />
        )}
        {invalid && (
          <p id={`${name}-error`} className="field-error">
            {config[name].trim()
              ? `Shorten this to ${MAX_LENGTH[name].toLocaleString("en")} characters.`
              : REQUIRED[name]}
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
          Realistic questions for the job you want, and private feedback on your
          answers.
        </p>
      </header>

      <main>
        <form
          className="setup-form"
          aria-label="Set up your interview"
          onSubmit={handleSubmit}
          noValidate
        >
          {textField("company_name", "Company name", "Bluefern Logistics", 1)}
          {textField(
            "company_description",
            "Company description",
            "What the company does, and for whom",
            2,
          )}
          {textField(
            "job_description",
            "Job description",
            "Paste the text of the job post",
            4,
          )}
          {textField(
            "resume",
            "Resume",
            "Paste it as text, without contact details",
            4,
          )}

          <div className="setup-options">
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
          </div>

          <div className="field">
            <div className="range-label">
              <label htmlFor="number_of_questions">Number of questions</label>
              <span>
                <output htmlFor="number_of_questions">
                  {config.number_of_questions}
                </output>
                <span id="questions-hint">, plus follow-ups</span>
              </span>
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
          </div>

          {error && <Alert title={error} />}

          <p className="privacy">
            <strong>Use fictional or redacted details.</strong> This is a demo. What
            you enter and answer is sent to Google Gemini for processing. Your resume
            is used only to personalize the questions. Nothing is saved to a database:
            the interview stays in the server's memory until you delete it, it
            expires, or the server restarts.
          </p>

          <Button type="submit" variant="primary" className="setup-start">
            Start interview
          </Button>
        </form>
      </main>
    </div>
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
