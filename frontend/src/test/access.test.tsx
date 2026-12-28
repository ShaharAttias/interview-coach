import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { api } from "../api/client";
import { App } from "../App";
import { AccessGate } from "../components/AccessGate";

// These tests replace fetch, so they run without a backend.

let replies: ([number, unknown] | "offline")[];
let sent: string[];
const user = userEvent.setup();

beforeEach(() => {
  replies = [];
  sent = [];
  vi.stubGlobal("fetch", async (url: string, init: RequestInit) => {
    sent.push(`${init.method} ${new URL(url).pathname} ${init.body ?? ""}`.trim());
    const reply = replies.shift();
    if (!reply) throw new Error("Unexpected request");
    if (reply === "offline") throw new TypeError("Failed to fetch");
    return new Response(JSON.stringify(reply[1]), { status: reply[0] });
  });
});

const open = () =>
  render(
    <AccessGate>
      <App />
    </AccessGate>,
  );
const start = () => screen.findByRole("button", { name: "Start interview" });

async function enter(code: string) {
  await user.clear(await screen.findByLabelText("Access code"));
  await user.type(screen.getByLabelText("Access code"), code);
  await user.click(screen.getByRole("button", { name: "Continue" }));
}

test("without a gate the app opens directly", async () => {
  replies = [[200, { granted: true }]];
  open();
  await start();
  expect(screen.queryByLabelText("Access code")).toBeNull();
});

test("the access code opens the demo", async () => {
  replies = [
    [200, { granted: false }],
    [403, { code: "wrong_code", message: "That access code isn't right" }],
    [200, { granted: true }],
  ];
  open();
  await enter("wrong");
  expect((await screen.findByRole("alert")).textContent).toContain("isn't right");
  expect(screen.queryByRole("button", { name: "Start interview" })).toBeNull();

  await enter("right");
  await start();
  expect(sent.at(-1)).toBe('POST /api/access {"code":"right"}');
  expect(JSON.stringify({ ...localStorage, ...sessionStorage })).not.toContain("right");
});

test("a sleeping server can be tried again", async () => {
  replies = ["offline", [200, { granted: true }]];
  open();
  await user.click(await screen.findByRole("button", { name: "Try again" }));
  await start();
});

test("when access ends, the code is asked again and typed text is kept", async () => {
  replies = [
    [200, { granted: true }],
    [401, { code: "access_required", message: "Enter the access code" }],
    [200, { granted: true }],
  ];
  open();
  await start();
  await user.type(screen.getByLabelText("Company name"), "Bluefern");
  await act(() => api.get("abc").catch(() => {}));

  await enter("right");
  await start();
  expect(screen.getByLabelText<HTMLInputElement>("Company name").value).toBe("Bluefern");
});
