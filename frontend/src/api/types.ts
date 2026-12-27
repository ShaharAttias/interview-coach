// These types mirror the backend models. Source: backend/models.py,
// interview_session.py, feedback_report.py and main.py (see also /docs).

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

export interface KnowledgeGapNote {
  question_label: string;
  topic: string;
  explanation: string;
}

export interface VerifiedQuote {
  question_label: string;
  quote: string;
  missing_details: {
    category: "method" | "diagnosis" | "implementation" | "result";
    text: string;
  }[];
}

export interface Feedback {
  strengths: Note[];
  demonstrated_knowledge_gaps: KnowledgeGapNote[];
  possible_knowledge_gaps: KnowledgeGapNote[];
  communication_feedback: Note[];
  verified_quotes: VerifiedQuote[];
  suggested_explanations: Note[];
}

export interface QuestionFeedback {
  label: string;
  question: Question;
  status: "analyzed" | "not_analyzed" | "skipped";
  answer: string | null;
  feedback: Feedback | null;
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
  summary: Feedback;
  recommendations: string[];
  questions: QuestionFeedback[];
}

export interface ErrorBody {
  code:
    | "validation_error"
    | "session_not_found"
    | "invalid_state"
    | "model_unavailable"
    | "model_invalid_response"
    | "http_error"
    | "internal_error";
  message: string;
  invalid_fields: string[];
}
