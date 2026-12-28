import type {
  ErrorBody,
  FeedbackReport,
  InterviewConfig,
  InterviewView,
} from "./types";

// In production the backend serves this page, so the API has the same origin.
const API_URL = (
  import.meta.env.VITE_API_URL || (import.meta.env.DEV ? "http://127.0.0.1:8000" : "")
).replace(/\/$/, "");

/** Sent when the server asks for the demo access code, for example after a restart. */
export const ACCESS_REQUIRED_EVENT = "interview-coach-access-required";

/** An error that the backend answered with. */
export class ApiError extends Error {
  readonly code: ErrorBody["code"];
  readonly invalidFields: string[];

  constructor(body: Partial<ErrorBody>) {
    super(body.message ?? "Request failed");
    this.code = body.code ?? "internal_error";
    this.invalidFields = body.invalid_fields ?? [];
  }
}

/** No usable answer arrived, so we cannot know whether the request worked. */
export class ConnectionError extends Error {}

async function request<T>(
  method: "GET" | "POST" | "DELETE",
  path: string,
  body?: unknown,
): Promise<T> {
  let response: Response;
  let data: unknown;

  try {
    response = await fetch(`${API_URL}${path}`, {
      method,
      headers: body ? { "Content-Type": "application/json" } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    });
    data = response.status === 204 ? undefined : await response.json();
  } catch {
    throw new ConnectionError("Could not reach the server");
  }

  if (!response.ok) {
    const error = new ApiError((data ?? {}) as Partial<ErrorBody>);
    if (error.code === "access_required") {
      window.dispatchEvent(new Event(ACCESS_REQUIRED_EVENT));
    }
    throw error;
  }

  return data as T;
}

const interview = (id: string) => `/api/interviews/${encodeURIComponent(id)}`;

export const api = {
  access: () => request<{ granted: boolean }>("GET", "/api/access"),
  enter: (code: string) =>
    request<{ granted: boolean }>("POST", "/api/access", { code }),
  create: (config: InterviewConfig) =>
    request<InterviewView>("POST", "/api/interviews", config),
  get: (id: string) => request<InterviewView>("GET", interview(id)),
  answer: (id: string, questionId: number, answer: string) =>
    request<InterviewView>("POST", `${interview(id)}/answer`, {
      question_id: questionId,
      answer,
    }),
  skip: (id: string, questionId: number) =>
    request<InterviewView>("POST", `${interview(id)}/skip`, {
      question_id: questionId,
    }),
  resume: (id: string) =>
    request<InterviewView>("POST", `${interview(id)}/resume`),
  continue: (id: string) =>
    request<InterviewView>("POST", `${interview(id)}/continue`),
  report: (id: string) =>
    request<FeedbackReport>("GET", `${interview(id)}/report`),
  delete: (id: string) => request<void>("DELETE", interview(id)),
};
