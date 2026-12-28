# InterviewCoach

Practice a job interview in Hebrew or English, by voice or text, with questions
based on a real job description and your resume. An Interviewer agent asks the
questions, a Coach agent reviews every answer privately, and you get a coaching
report at the end.

This is a proof of concept. The two agents run on a small agent harness written for
this project, without an agent framework.

## Live demo

> **Demo URL: _not deployed yet. Add the Render URL here._**

- The demo asks for an access code, which is shared privately.
- It runs on a free server that sleeps after about 15 minutes without traffic. The
  first visit can then take about a minute, and unfinished interviews are lost.
- Usage is limited, so the demo may ask you to come back later.
- **Please use fictional or redacted details.** See [Privacy](#privacy).

## Features

- A plan of 10–25 technical, behavioral or mixed questions for the job
- Follow-up questions based on what you actually said
- Voice input in the browser, with a transcript that you can edit before sending
- Hebrew (right to left) and English interviews
- Concerns that are tracked, and marked as resolved when a follow-up answer clears
  them up
- A report with strengths, priorities, a practice plan and a review of every answer

## Architecture

```mermaid
flowchart TD
    Candidate <-->|voice or text| UI[React frontend]
    UI <-->|REST| API[FastAPI API]
    API --> Orchestrator[Interview orchestrator]
    Orchestrator <--> Memory[(Shared session memory)]
    Orchestrator -->|plan, follow-up| Interviewer[Interviewer Agent]
    Orchestrator -->|review an answer| Coach[Coach Agent]
    Interviewer --> Harness[Custom Agent Harness]
    Coach --> Harness
    Harness <--> Gemini[Gemini API]
    Interviewer -.->|optional history lookup| Registry[Tool Registry]
    Registry -.-> Harness
    Orchestrator --> Report[Deterministic report generator]
    Memory --> Report
```

The orchestrator is ordinary Python code. It decides which agent runs next and
enforces the rules, and the agents decide only what needs judgment.

### The agents

| | Interviewer Agent | Coach Agent |
| --- | --- | --- |
| **Does** | Plans the questions and writes follow-ups | Reviews each answer |
| **Sees** | The job, the resume (for the plan only) and the answers | The job and the answers, but never the resume |
| **Returns** | A plan, or a follow-up decision | Strengths, mistakes, unclear points and missing details |
| **Tools** | `get_topic_history`, when there are earlier answers | None |

They do not talk to each other directly. They exchange structured data through the
session:

1. The Coach analyzes an answer and says whether a follow-up would help.
2. Only then, and only within the limits, the Interviewer sees that analysis and
   decides whether to ask a follow-up, and which one.
3. The Coach compares the follow-up answer with the open concerns of the original
   answer. Each one becomes resolved, partially resolved or stays open.

The report is built from these saved results by plain Python code. No model is called,
so the report cannot add new claims, and the same session always gives the same report.

### The agent harness

[`agent_harness.py`](backend/core/agent_harness.py) and
[`tool_registry.py`](backend/core/tool_registry.py) implement tool calling by hand:

1. A tool is registered with a name, a description, a JSON Schema and a function.
2. The harness sends the conversation and the tool definitions to Gemini.
3. If the model requests a tool, the harness validates the arguments against the
   schema, runs the function and returns the result to the model.
4. This repeats until the model gives a final answer or reaches the step limit.

An unknown tool, invalid arguments or a failing tool becomes an error result that the
model can react to. Incomplete answers are rejected. Agents that return structured
data use a JSON schema, and the result is validated again with Pydantic.

Most steps need a single model call without tools. The history tool is optional: the
model may choose not to use it.

## Safeguards

These reduce risk. They do not guarantee that the model's judgment is correct.

**Coaching**

- At most one follow-up per question and five per interview. Near-identical follow-ups
  are blocked.
- A mistake, and every "resolved" status, must quote the candidate's own words. Python
  checks that the quote is really there.
- Follow-ups that misquote the candidate or mention technical names nobody used are
  replaced or dropped.
- Suggested explanations are presented as general knowledge, not as the candidate's
  experience.
- An answer is saved before it is analyzed. If a model call fails, the interview can
  resume from that step or continue without the analysis.

**Public demo**

- An access code checked by the server, an `HttpOnly` cookie, and origin checks
- Each browser can open only the interviews it created
- Limits on text length, requests, new interviews, open interviews, simultaneous model
  calls and daily model calls. Every request to Gemini counts, including retries.
- Interviews expire after two hours without use
- The production server refuses to start if its security settings are missing
- Resumes and answers are not written to the logs

This is basic protection for a demo, not production-grade security. The limits are in
memory and reset on restart, so they are **not a spending cap**. For that, set a
[project spend cap](https://ai.google.dev/gemini-api/docs/billing#project-spend-caps)
in Google AI Studio, and use a separate API key for the demo.

### Privacy

- What you type or say in an interview is processed by the Google Gemini API, under
  Google's terms.
- Voice input uses the browser's speech recognition. Some browsers send the audio to an
  external service. InterviewCoach receives only the text.
- Interviews are kept in the server's memory only. There is no permanent history: they
  disappear when you delete them, when they expire or when the server restarts.

## Technology

- **Frontend:** React 19, TypeScript, Vite, Web Speech API
- **Backend:** Python 3.12, FastAPI, Pydantic
- **AI:** Gemini through the Google Gen AI SDK, with a custom agent harness
- **Deployment:** one Docker container, with a Render Blueprint

## Repository

```text
backend/
  agents/        Interviewer and Coach: prompts, schemas and checks
  core/          Agent harness, tool registry, Gemini client, settings, limits
  services/      Orchestrator, session state and report
  api/           Endpoints, demo access and error responses
  tests/         Automated tests (Gemini is mocked)
  smoke_tests/   Manual checks that call the real Gemini API
  main.py        Creates the app
frontend/src/
  api/           API client and types
  components/    Shared parts of the interface
  hooks/         Interview state and speech input
  screens/       Setup, interview and report
  styles/  test/
docs/            Known limitations
Dockerfile       Builds the frontend and runs everything with FastAPI
render.yaml      Render configuration
start.sh         Starts both servers for local development
```

## Run it locally

You need Python 3.12, Node.js 24 and a
[Gemini API key](https://aistudio.google.com/apikey).

```bash
python3.12 -m venv backend/.venv
backend/.venv/bin/pip install -r backend/requirements.txt
(cd frontend && npm install)
cp backend/.env.example backend/.env   # then add your GEMINI_API_KEY
./start.sh
```

This opens <http://localhost:5173>. Press Ctrl+C to stop both servers. Local
development needs no access code. All settings are listed in
[`backend/.env.example`](backend/.env.example).

### With Docker

This runs the production image, including the access code:

```bash
docker build -t interview-coach .

read -rs "GEMINI_API_KEY?Gemini API key: " && export GEMINI_API_KEY     # zsh
read -rs "DEMO_ACCESS_CODE?Access code (12+ characters): " && export DEMO_ACCESS_CODE

docker run --rm -p 127.0.0.1:8090:10000 \
  -e GEMINI_API_KEY -e DEMO_ACCESS_CODE \
  -e ALLOWED_ORIGINS=http://localhost:8090 \
  interview-coach
```

Then open <http://localhost:8090>. The secrets are passed only when the container
runs. They are never part of the image.

### On Render

[`render.yaml`](render.yaml) describes one free web service. In Render choose
**New > Blueprint**, select the repository, and enter `GEMINI_API_KEY` and
`DEMO_ACCESS_CODE` when asked. The public address is detected automatically. With a
custom domain, set `ALLOWED_ORIGINS` to its `https://` address.

## Tests

```bash
(cd backend && .venv/bin/python -m unittest)   # 156 tests
(cd frontend && npm test)                       # 47 tests
(cd frontend && npm run build)                 # type check and production build
```

These tests never contact Gemini: its responses are mocked. They cover the
program's logic, including access, isolation, limits and expiry, but not the quality of
the coaching.

The files in `backend/smoke_tests` call the real model with fictional candidates and
**use API credits**. Run them on purpose, for example
`.venv/bin/python -m smoke_tests.interview` from the `backend` folder.

## Known limitations

- The model can misjudge an answer, miss a mistake or ask a weak follow-up.
- English technical terms inside Hebrew speech are sometimes transcribed incorrectly.
  Review the transcript before sending it.
- Voice input depends on the browser. Typing always works.
- Interviews are temporary, and the server must run as a single process.
- The free demo has cold starts and limited usage.

More details are in [docs/known-limitations.md](docs/known-limitations.md).

## Possible next steps

- Saved interview history, and coaching that learns from earlier interviews
- Systematic evaluation of the coaching quality
- More robust speech recognition for mixed Hebrew and English
- Real user accounts and production-grade security
