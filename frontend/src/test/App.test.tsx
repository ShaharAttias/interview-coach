import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import type { FeedbackReport, InterviewView, Question } from "../api/types";
import { App } from "../App";

// These tests replace fetch, so they run without a backend.

type Reply = { status?: number; body?: unknown } | "offline" | Promise<Response>;

let replies: Reply[];
let requests: { method: string; path: string; body: unknown }[];

beforeEach(() => {
  replies = [];
  requests = [];
  vi.stubGlobal("fetch", async (url: string, init: RequestInit) => {
    requests.push({
      method: init.method!,
      path: new URL(url).pathname.replace("/api/interviews", ""),
      body: init.body ? JSON.parse(init.body as string) : undefined,
    });
    const reply = replies.shift();
    if (!reply) throw new Error(`Unexpected request: ${init.method} ${url}`);
    if (reply === "offline") throw new TypeError("Failed to fetch");
    if (reply instanceof Promise) return reply;
    return respond(reply.body, reply.status);
  });
});

function respond(body: unknown, status = 200) {
  return new Response(status === 204 ? null : JSON.stringify(body), { status });
}

const failure = (status: number, code: string, invalid_fields: string[] = []) => ({
  status,
  body: { code, message: "INTERNAL-MESSAGE", invalid_fields },
});

function question(id: number, changes: Partial<Question> = {}): Question {
  return {
    id,
    text: `Question text ${id}?`,
    topic: "Python",
    is_follow_up: false,
    parent_question_id: null,
    ...changes,
  };
}

function view(changes: Partial<InterviewView> = {}): InterviewView {
  return {
    session_id: "abc",
    language: "en",
    status: "awaiting_answer",
    is_completed: false,
    current_question: question(1),
    completed_questions: 0,
    total_questions: 10,
    answered_questions: 0,
    skipped_questions: 0,
    follow_ups_asked: 0,
    recovery_available: false,
    ...changes,
  };
}

const saved = (changes: Partial<InterviewView> = {}) =>
  view({ status: "analyzing", answered_questions: 1, ...changes });

const second = view({ current_question: question(2), completed_questions: 1 });

const user = userEvent.setup();
const button = (name: string | RegExp) => screen.findByRole("button", { name });
const answerBox = () => screen.getByLabelText<HTMLTextAreaElement>("Your answer");
const paths = () => requests.map(({ method, path }) => `${method} ${path}`);

async function openInterview(first = view()) {
  sessionStorage.setItem(
    "interview-coach-session",
    JSON.stringify({ sessionId: "abc", companyName: "Bluefern", interviewType: "mixed" }),
  );
  replies.unshift({ body: first });
  render(<App />);
  await screen.findByRole("progressbar");
  requests = [];
}

async function submit(text = "My answer") {
  await user.type(answerBox(), text);
  await user.click(await button("Submit answer"));
}

async function fillSetup() {
  await user.type(screen.getByLabelText("Company name"), "Bluefern");
  await user.type(screen.getByLabelText("Company description"), "Software");
  await user.type(screen.getByLabelText("Job description"), "Python");
  await user.type(screen.getByLabelText("Resume"), "SECRET-RESUME");
}

// Setup

test("setup shows which fields are missing and sends nothing", async () => {
  render(<App />);
  await user.click(await button("Start interview"));

  expect(screen.getByText("Enter the company name.")).toBeTruthy();
  expect(document.activeElement).toBe(screen.getByLabelText("Company name"));
  expect(requests).toEqual([]);
});

test("setup creates an interview and never stores the resume", async () => {
  let finish!: (response: Response) => void;
  replies = [new Promise((resolve) => (finish = resolve))];
  render(<App />);
  await fillSetup();
  await user.click(screen.getByLabelText("Hebrew"));
  await user.click(screen.getByLabelText("Technical"));
  await user.click(await button("Start interview"));

  expect(await screen.findByText("Writing your interview questions")).toBeTruthy();
  finish(respond(view(), 201));

  expect(await screen.findByText("Question text 1?")).toBeTruthy();
  expect(requests).toEqual([
    {
      method: "POST",
      path: "",
      body: {
        company_name: "Bluefern",
        company_description: "Software",
        job_description: "Python",
        resume: "SECRET-RESUME",
        language: "he",
        interview_type: "technical",
        number_of_questions: 10,
      },
    },
  ]);
  const stored = JSON.stringify({ ...sessionStorage, ...localStorage });
  expect(stored).not.toContain("SECRET-RESUME");
});

test("a failed creation keeps the form", async () => {
  replies = [failure(503, "model_unavailable")];
  render(<App />);
  await fillSetup();
  await user.click(await button("Start interview"));

  expect(await screen.findByText(/couldn't be prepared/)).toBeTruthy();
  expect(screen.getByLabelText<HTMLTextAreaElement>("Resume").value).toBe("SECRET-RESUME");
  expect(document.body.textContent).not.toContain("INTERNAL-MESSAGE");
});

// Interview

test("a follow-up does not move the progress bar", async () => {
  await openInterview();
  const progress = () =>
    screen.getByRole("progressbar").getAttribute("aria-valuenow");
  replies = [
    {
      body: view({
        current_question: question(11, { is_follow_up: true, parent_question_id: 1 }),
        answered_questions: 1,
        follow_ups_asked: 1,
      }),
    },
    { body: second },
  ];

  await submit();
  expect(await screen.findByText("Follow-up to question 1")).toBeTruthy();
  expect(screen.getByText("Question 1 of 10")).toBeTruthy();
  expect(progress()).toBe("0");
  expect(answerBox().value).toBe("");

  await submit("More detail");
  expect(await screen.findByText("Question 2 of 10")).toBeTruthy();
  expect(progress()).toBe("1");
  expect(requests[1].body).toEqual({ question_id: 11, answer: "More detail" });
});

test("an answer is sent once, even with a double click", async () => {
  let finish!: (response: Response) => void;
  await openInterview();
  replies = [new Promise((resolve) => (finish = resolve))];
  await user.type(answerBox(), "My answer");
  await user.dblClick(await button("Submit answer"));

  expect(screen.getByText(/Preparing what comes next/)).toBeTruthy();
  expect(answerBox().value).toBe("My answer"); // Kept until confirmed
  finish(respond(second));

  await screen.findByText("Question text 2?");
  expect(paths()).toEqual(["POST /abc/answer"]);
});

test("a question can be skipped", async () => {
  await openInterview();
  replies = [{ body: second }];
  await user.click(await button("Skip question"));

  await screen.findByText("Question text 2?");
  expect(requests[0]).toEqual({
    method: "POST",
    path: "/abc/skip",
    body: { question_id: 1 },
  });
});

test("Hebrew interviews are right to left", async () => {
  await openInterview(
    view({ language: "he", current_question: question(1, { text: "מה בנית?" }) }),
  );
  expect(screen.getByText("מה בנית?").closest("[dir]")!.getAttribute("dir")).toBe("rtl");
  expect(answerBox().dir).toBe("rtl");
});

// Recovery

test("a failed analysis can be retried without sending the answer again", async () => {
  await openInterview();
  replies = [
    failure(503, "model_unavailable"),
    { body: saved({ recovery_available: true }) },
    { body: second },
  ];
  await submit();

  await screen.findByText(/Your answer is saved/);
  expect(answerBox().value).toBe("My answer");
  expect(screen.queryByRole("button", { name: "Submit answer" })).toBeNull();
  await user.click(await button("Retry analysis"));

  await screen.findByText("Question text 2?");
  expect(paths()).toEqual(["POST /abc/answer", "GET /abc", "POST /abc/resume"]);
});

test("a failed analysis can be passed", async () => {
  await openInterview(saved({ recovery_available: true }));
  expect(screen.queryByLabelText("Your answer")).toBeNull(); // Only on the server
  replies = [{ body: second }];
  await user.click(await button("Continue without analysis"));

  await screen.findByText("Question text 2?");
  expect(paths()).toEqual(["POST /abc/continue"]);
});

test("after a lost connection a saved answer is not sent again", async () => {
  await openInterview();
  replies = ["offline", "offline", { body: second }];
  await submit();

  await screen.findByText("The connection to the server was lost");
  expect(answerBox().value).toBe("My answer");
  await user.click(await button("Reconnect"));

  await screen.findByText("Question text 2?");
  expect(paths()).toEqual(["POST /abc/answer", "GET /abc", "GET /abc"]);
});

test("an answer that never arrived can be submitted again", async () => {
  await openInterview();
  replies = ["offline", { body: view() }, { body: second }];
  await submit();

  await screen.findByText(/Your answer wasn't received/);
  expect(answerBox().value).toBe("My answer");
  await user.click(await button("Submit answer"));
  await screen.findByText("Question text 2?");
});

test("ongoing processing is not shown as a failure", async () => {
  await openInterview(saved());
  expect(screen.getByText(/Your answer is saved. Preparing/)).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Retry analysis" })).toBeNull();

  replies = [{ body: second }];
  await screen.findByText("Question text 2?", {}, { timeout: 4000 });
  expect(paths()).toEqual(["GET /abc"]);
});

test("a missing session leads back to setup", async () => {
  await openInterview();
  replies = [failure(404, "session_not_found")];
  await submit();

  await screen.findByText("This interview is no longer available");
  await user.click(await button("Set up a new interview"));
  expect(await button("Start interview")).toBeTruthy();
  expect(sessionStorage.length).toBe(0);
});

test("exit asks first, and reports a failed deletion", async () => {
  await openInterview();
  replies = ["offline", { status: 204 }];
  await user.click(await button("Exit interview"));
  await user.click(await button("Exit and delete"));

  await screen.findByText("The interview couldn't be deleted");
  await user.click(await button("Exit and delete"));
  expect(await button("Start interview")).toBeTruthy();
  expect(paths()).toEqual(["DELETE /abc", "DELETE /abc"]);
});

// Report

const EMPTY_FEEDBACK = {
  strengths: [],
  demonstrated_knowledge_gaps: [],
  possible_knowledge_gaps: [],
  communication_feedback: [],
  verified_quotes: [],
  suggested_explanations: [],
};

const FEEDBACK = {
  ...EMPTY_FEEDBACK,
  demonstrated_knowledge_gaps: [
    { question_label: "1", topic: "אינדקסים", explanation: "טעות" },
  ],
  possible_knowledge_gaps: [
    { question_label: "1", topic: "Caching", explanation: "לא ברור" },
  ],
  verified_quotes: [
    {
      question_label: "1",
      quote: "the search  was slow, I, I fixed it",
      missing_details: [{ category: "method" as const, text: "לא צוין באיזו דרך פעלת." }],
    },
  ],
  suggested_explanations: [{ question_label: "1", text: "הסבר כללי" }],
};

const REPORT: FeedbackReport = {
  session_id: "abc",
  language: "he",
  company_name: "Bluefern",
  interview_type: "technical",
  notice: "המשוב נועד לתרגול בלבד.",
  statistics: {
    total_questions: 10,
    answered_questions: 2,
    skipped_questions: 8,
    follow_ups_asked: 0,
    follow_ups_answered: 0,
    follow_ups_skipped: 0,
    answers_not_analyzed: 1,
  },
  summary: FEEDBACK,
  recommendations: ["כדאי לחזור על הנושא"],
  questions: [
    { label: "1", question: question(1), status: "analyzed", answer: "Answer one", feedback: FEEDBACK },
    { label: "2", question: question(2), status: "not_analyzed", answer: "Answer two", feedback: null },
    { label: "3", question: question(3), status: "skipped", answer: null, feedback: null },
  ],
};

const completed = view({
  status: "completed",
  is_completed: true,
  current_question: null,
  completed_questions: 10,
});

test("the report shows the backend's feedback in separate sections", async () => {
  await openInterview();
  replies = [{ body: completed }, "offline", { body: REPORT }];
  await user.click(await button("Skip question"));
  await user.click(await button("Load report again"));
  await screen.findByRole("heading", { name: "Your coaching report" });

  const region = (name: string) => within(screen.getByRole("region", { name }));
  expect(region("Mistakes to correct").getByText("אינדקסים")).toBeTruthy();
  expect(region("Mistakes to correct").queryByText("Caching")).toBeNull();
  expect(region("Possibly unclear").getByText("Caching")).toBeTruthy();
  expect(region("Strengths").getByText("No specific strengths were noted.")).toBeTruthy();

  const experience = region("Your experience");
  expect(experience.getByRole("blockquote").textContent).toBe(
    "the search  was slow, I, I fixed it",
  );
  expect(experience.queryByText("הסבר כללי")).toBeNull();
  expect(region("Suggested explanations").getByText("הסבר כללי")).toBeTruthy();
  expect(screen.getByText("המשוב נועד לתרגול בלבד.").closest("[dir=rtl]")).toBeTruthy();

  const questions = region("Question by question");
  expect(questions.getByText("Not analyzed")).toBeTruthy();
  expect(questions.getByText("Skipped")).toBeTruthy();
  expect(questions.getByText("Answer two")).toBeTruthy();

  const details = document.getElementById("question-1") as HTMLDetailsElement;
  expect(details.open).toBe(false);
  await user.click(region("Mistakes to correct").getByRole("button", { name: "Question 1" }));
  expect(details.open).toBe(true);
});

test("starting a new interview deletes the old one after confirmation", async () => {
  await openInterview();
  replies = [{ body: completed }, { body: REPORT }, { status: 204 }];
  await user.click(await button("Skip question"));
  await user.click(await button("Start new interview"));
  expect(paths()).not.toContain("DELETE /abc");

  await user.click(await button("Delete and start new"));
  expect(await button("Start interview")).toBeTruthy();
  await waitFor(() => expect(paths()).toContain("DELETE /abc"));
});
