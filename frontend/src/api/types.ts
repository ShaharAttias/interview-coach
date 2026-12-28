// These types mirror the backend models. Source: models.py,
// services/ and api/ in the backend (see also /docs).

export type Language = "he" | "en";
export type InterviewType = "technical" | "behavioral" | "mixed";

export interface InterviewConfig {
  company_name: string;
  company_description: string;
  job_description: string;
  resume: string;
  language: Language;
  interview_type: InterviewType;
  number_of_questions: number;
}

export interface Question {
  id: number;
  text: string;
  topic: string;
  is_follow_up: boolean;
  parent_question_id: number | null;
}

export type SessionStatus =
  | "created"
  | "awaiting_answer"
  | "analyzing"
  | "deciding"
  | "completed";

export interface InterviewView {
  session_id: string;
  language: Language;
  status: SessionStatus;
  is_completed: boolean;
  current_question: Question | null;
  completed_questions: number;
  total_questions: number;
  answered_questions: number;
  skipped_questions: number;
  follow_ups_asked: number;
  recovery_available: boolean;
}

export interface Note {
  question_label: string;
  text: string;
}

export type ConcernStatus = "unresolved" | "partially_resolved" | "resolved";

export interface ReportConcern {
  question_label: string;
  kind: "mistake" | "unclear" | "missing_detail";
  status: ConcernStatus;
  topic: string;
  text: string;
  quote: string | null;
  detail: "method" | "diagnosis" | "implementation" | "result" | null;
  /** What the follow-up answer changed. Null if nothing dealt with it. */
  clarification: {
    question_label: string;
    explanation: string;
    evidence: string | null;
  } | null;
}

export interface AnswerReview {
  label: string;
  question: Question;
  status: "analyzed" | "not_analyzed" | "skipped";
  answer: string | null;
  strengths: string[];
  concerns: ReportConcern[];
  communication: string[];
  experience_quotes: string[];
}

export interface QuestionGroup {
  original: AnswerReview;
  follow_up: AnswerReview | null;
  suggested_explanation: string | null;
}

export interface PracticeItem {
  kind: ReportConcern["kind"] | "skipped" | "not_analyzed";
  text: string;
  question_labels: string[];
}

export interface FeedbackReport {
  session_id: string;
  language: Language;
  company_name: string;
  interview_type: InterviewType;
  notice: string;
  statistics: {
    total_questions: number;
    answered_questions: number;
    skipped_questions: number;
    follow_ups_asked: number;
    follow_ups_answered: number;
    follow_ups_skipped: number;
    answers_not_analyzed: number;
  };
  strengths: Note[];
  priorities: ReportConcern[];
  more_priorities: number;
  communication: Note[];
  practice_plan: PracticeItem[];
  questions: QuestionGroup[];
}

export interface ErrorBody {
  code:
    | "validation_error"
    | "session_not_found"
    | "access_required"
    | "wrong_code"
    | "origin_not_allowed"
    | "too_large"
    | "limit_reached"
    | "invalid_state"
    | "model_unavailable"
    | "model_invalid_response"
    | "http_error"
    | "internal_error";
  message: string;
  invalid_fields: string[];
}
