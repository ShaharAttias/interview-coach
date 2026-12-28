import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { InterviewView } from "../api/types";
import { App } from "../App";

// The browser's speech recognition is replaced with a fake that the tests
// control. No microphone or network is used.

class FakeRecognition {
  static all: FakeRecognition[] = [];

  lang = "";
  continuous = false;
  interimResults = false;
  onstart: (() => void) | null = null;
  onresult: ((event: unknown) => void) | null = null;
  onerror: ((event: unknown) => void) | null = null;
  onend: (() => void) | null = null;
  start = vi.fn();
  stop = vi.fn();
  abort = vi.fn();

  constructor() {
    FakeRecognition.all.push(this);
  }

  /** Each item is [text, isFinal]. Like a browser, always send the full list. */
  results(...items: [string, boolean][]) {
    const results = items.map(([transcript, isFinal]) =>
      Object.assign([{ transcript, confidence: 1 }], { isFinal }),
    );
    act(() => this.onresult?.({ results, resultIndex: 0 }));
  }

  fail(error: string) {
    act(() => {
      this.onerror?.({ error });
      this.onend?.();
    });
  }

  end() {
    act(() => this.onend?.());
  }
}

const user = userEvent.setup();
const latest = () => FakeRecognition.all.at(-1)!;
const box = () => screen.getByLabelText<HTMLTextAreaElement>("Your answer");
const button = (name: string) => screen.getByRole<HTMLButtonElement>("button", { name });
const press = (name: string) => user.click(button(name));

let sent: { path: string; body: unknown }[];
let replies: unknown[];

const view = (id: number, changes: Partial<InterviewView> = {}): InterviewView => ({
  session_id: "abc",
  language: "en",
  status: "awaiting_answer",
  is_completed: false,
  current_question: {
    id,
    text: `Question text ${id}?`,
    topic: "Python",
    is_follow_up: false,
    parent_question_id: null,
  },
  completed_questions: id - 1,
  total_questions: 10,
  answered_questions: 0,
  skipped_questions: 0,
  follow_ups_asked: 0,
  recovery_available: false,
  ...changes,
});

beforeEach(() => {
  FakeRecognition.all = [];
  sent = [];
  vi.stubGlobal("webkitSpeechRecognition", FakeRecognition);
  vi.stubGlobal("fetch", async (url: string, init: RequestInit) => {
    if (init.body) {
      sent.push({
        path: new URL(url).pathname,
        body: JSON.parse(init.body as string),
      });
    }
    const reply = replies.shift();
    if (!reply) throw new TypeError("offline");
    return new Response(JSON.stringify(reply));
  });
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

async function open(changes: Partial<InterviewView> = {}) {
  sessionStorage.setItem(
    "interview-coach-session",
    JSON.stringify({ sessionId: "abc", companyName: "Bluefern", interviewType: "mixed" }),
  );
  replies = [view(1, changes)];
  const result = render(<App />);
  await screen.findByLabelText("Your answer");
  return result;
}

async function listen() {
  await press("Start speaking");
  act(() => latest().onstart?.());
}

test("without browser support, typing still works", async () => {
  vi.stubGlobal("webkitSpeechRecognition", undefined);
  await open();

  expect(screen.getByText(/isn't available in this browser/)).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Start speaking" })).toBeNull();
  await user.type(box(), "Typed");
  expect(button("Submit answer").disabled).toBe(false);
});

test("the standard constructor is preferred over the prefixed one", async () => {
  class Standard extends FakeRecognition {}
  vi.stubGlobal("SpeechRecognition", Standard);
  await open();
  await press("Start speaking");
  expect(latest()).toBeInstanceOf(Standard);
});

test.each([
  ["en", "en-US"],
  ["he", "he-IL"],
] as const)("interview language %s listens in %s", async (language, locale) => {
  await open({ language });
  await listen();
  expect(latest().lang).toBe(locale);
  expect(latest().interimResults).toBe(true);
  expect(latest().continuous).toBe(true);

  latest().results(["שלום", false]);
  expect(screen.getByText("שלום").getAttribute("dir")).toBe(
    language === "he" ? "rtl" : "ltr",
  );
});

test("the user sees each stage from start to stop", async () => {
  await open();
  expect(screen.getByText("Speak your answer, or type it.")).toBeTruthy();
  expect(screen.getByText(/Review your transcript before submitting/)).toBeTruthy();

  await press("Start speaking");
  expect(screen.getByText(/Allow microphone access/)).toBeTruthy();
  act(() => latest().onstart?.());
  expect(screen.getByText(/^Listening\. Stop when/)).toBeTruthy();

  await press("Stop speaking");
  expect(latest().stop).toHaveBeenCalledOnce();
  expect(screen.getByText("Finishing the transcription.")).toBeTruthy();
  expect(button("Stop speaking").disabled).toBe(true);

  latest().results(["Last words", true]); // Arrives after stop
  latest().end();
  expect(box().value).toBe("Last words");
  expect(screen.getByText(/Microphone off/)).toBeTruthy();
  expect(sent).toEqual([]); // Never submitted automatically
});

test("interim text is shown apart, and finished text is added once", async () => {
  await open();
  await listen();
  const speech = latest();

  speech.results(["I would", false]);
  expect(box().value).toBe("");
  expect(screen.getByText("I would")).toBeTruthy();

  speech.results(["I would add an index", true]);
  speech.results(["I would add an index", true]); // The same event again
  speech.results(["I would add an index", true], [" and test", false]);
  expect(box().value).toBe("I would add an index");
  expect(screen.getByText("and test")).toBeTruthy();

  speech.results(["I would add an index", true], [" and test it", true]);
  expect(box().value).toBe("I would add an index and test it");
  expect(screen.queryByText("and test")).toBeNull();
});

test("typed text is kept, before, during and after speaking", async () => {
  await open();
  await user.type(box(), "Typed first.");
  await listen();
  latest().results(["Spoken", true]);
  await user.type(box(), "!");
  latest().results(["Spoken", true], ["more", true]);
  latest().end();

  await listen(); // A second recording starts with a new result list
  latest().results(["Again", true]);
  expect(FakeRecognition.all).toHaveLength(2);
  expect(box().value).toBe("Typed first. Spoken! more Again");
});

test("words that were never finalized are kept when listening ends", async () => {
  await open();
  await listen();
  latest().results(["half a sentence", false]);
  latest().end();
  expect(box().value).toBe("half a sentence");
  expect(screen.getByText(/Listening stopped/)).toBeTruthy();
});

test("a browser that never reports the end does not get stuck", async () => {
  await open();
  await listen();
  latest().results(["Words", false]);
  vi.useFakeTimers();
  act(() => button("Stop speaking").click());
  act(() => vi.advanceTimersByTime(5000));
  expect(box().value).toBe("Words");
  expect(button("Start speaking").disabled).toBe(false);
});

test.each([
  ["not-allowed", /access is blocked/],
  ["no-speech", /No speech was heard/],
  ["network", /couldn't be reached/],
  ["audio-capture", /No working microphone/],
  ["service-not-allowed", /turned off/],
  ["language-not-supported", /interview language/],
  ["something-new", /stopped working/],
])("error %s is explained, and speaking can be retried", async (code, message) => {
  await open();
  await user.type(box(), "Kept");
  await listen();
  latest().fail(code);

  expect(screen.getByText(message)).toBeTruthy();
  expect(box().value).toBe("Kept");
  expect(button("Submit answer").disabled).toBe(false);
  await press("Start speaking");
  expect(FakeRecognition.all).toHaveLength(2);
});

test("an exception while starting is handled", async () => {
  await open();
  vi.stubGlobal(
    "webkitSpeechRecognition",
    class extends FakeRecognition {
      start = vi.fn(() => {
        throw new Error("InvalidStateError");
      });
    },
  );
  await press("Start speaking");
  expect(screen.getByText(/stopped working/)).toBeTruthy();
});

test("repeated presses never run two recordings", async () => {
  await open();
  act(() => {
    button("Start speaking").click();
    button("Start speaking").click();
  });
  expect(FakeRecognition.all).toHaveLength(1);

  await press("Stop speaking"); // Before the browser really started
  expect(latest().abort).toHaveBeenCalled();
  expect(button("Start speaking")).toBeTruthy();
});

test("the edited transcript is submitted, and only after stopping", async () => {
  await open();
  await listen();
  latest().results(["I used an index", true]);
  expect(button("Submit answer").disabled).toBe(true);

  await press("Stop speaking");
  latest().end();
  await user.clear(box());
  await user.type(box(), "I used pagination");
  replies = [view(2)];
  await press("Submit answer");

  await screen.findByText("Question text 2?");
  expect(sent).toEqual([
    {
      path: "/api/interviews/abc/answer",
      body: { question_id: 1, answer: "I used pagination" },
    },
  ]);
});

test("skipping while listening cannot change the next question's answer", async () => {
  await open();
  await listen();
  const old = latest();
  replies = [view(2)];
  await press("Skip question");
  await screen.findByText("Question text 2?");

  expect(old.abort).toHaveBeenCalled();
  expect(old.onresult).toBeNull();
  old.results(["Late words", true]);
  old.end();
  expect(box().value).toBe("");
  expect(screen.getByText("Speak your answer, or type it.")).toBeTruthy();
});

test("opening the exit dialog and leaving the screen release the microphone", async () => {
  const { unmount } = await open();
  await listen();
  await press("Exit interview");
  expect(latest().abort).toHaveBeenCalledOnce();
  await press("Cancel");

  await listen();
  unmount();
  expect(latest().abort).toHaveBeenCalledOnce();
  expect(latest().onend).toBeNull();
});
