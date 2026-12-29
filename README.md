# InterviewCoach

An AI-powered interview preparation platform built with a custom agent harness and multi-agent architecture.

InterviewCoach generates personalized interview questions, adapts through contextual follow-ups, and provides actionable feedback based on the candidate's answers.

**[Try the live demo](https://interview-coach-xgu2.onrender.com)**

## Features

- Personalized interviews based on a job description and resume.
- Two cooperating AI agents: Interviewer and Coach.
- Context-aware follow-up questions.
- Shared session memory and concern tracking.
- Voice input with editable transcription.
- Hebrew and English support.
- Personalized feedback and practice recommendations.

## Application Preview

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/screenshots/01-interview-setup.png" alt="Interview setup screen">
      <br><strong>Interview setup.</strong> Enter the company, job description, and resume.
    </td>
    <td width="50%" valign="top">
      <img src="docs/screenshots/02-interview-question.png" alt="Interview question screen">
      <br><strong>Interview question.</strong> Answer by voice or text, and edit before submitting.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/screenshots/03-adaptive-follow-up.png" alt="Adaptive follow-up screen">
      <br><strong>Adaptive follow-up.</strong> A follow-up question based on the candidate's own words.
    </td>
    <td width="50%" valign="top">
      <img src="docs/screenshots/04-coaching-report.png" alt="Coaching report screen">
      <br><strong>Coaching report.</strong> An overview of the interview and its strengths.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/screenshots/05-report-priorities.png" alt="Priorities screen">
      <br><strong>Priorities.</strong> Mistakes and unclear points, linked to the answers.
    </td>
    <td width="50%" valign="top">
      <img src="docs/screenshots/06-question-review.png" alt="Question review screen">
      <br><strong>Question review.</strong> A concern resolved by the follow-up answer.
    </td>
  </tr>
</table>

<sub>Screenshots of the running application, using a fictional candidate and scripted AI responses.</sub>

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

### Multi-Agent Workflow

| Component | Responsibility |
| --- | --- |
| Interviewer Agent | Generates interview questions and decides when clarification is needed. |
| Coach Agent | Analyzes answers, identifies knowledge gaps, and tracks resolved concerns. |
| Orchestrator | Coordinates the agents, manages interview state, and enforces execution limits. |
| Agent Harness | Handles model execution, tool calling, validation, and error handling. |
| Report Generator | Builds the final feedback report from stored analyses without additional LLM calls. |

The agents exchange structured information through shared session memory.

### Reliability

- Custom agent harness implemented without an agent framework.
- Manual tool calling with JSON Schema validation.
- Structured outputs validated with Pydantic.
- Evidence-grounded feedback and bounded follow-up execution.
- Session isolation, expiration, and API usage limits.

## Tech Stack

| Layer | Technologies |
| --- | --- |
| Frontend | React, TypeScript, Vite |
| Backend | Python, FastAPI, Pydantic |
| AI | Google Gemini, custom Agent Harness |
| Speech-to-text | Web Speech API |
| Deployment | Docker, Render |

## Project Structure

```text
interview-coach/
├── backend/
│   ├── agents/
│   ├── api/
│   ├── core/
│   ├── services/
│   ├── tests/
│   └── smoke_tests/
├── frontend/
├── docs/
├── Dockerfile
├── render.yaml
└── start.sh
```

## Getting Started

Requires Python 3.12, Node.js 24, and a Gemini API key.

```bash
git clone https://github.com/ShaharAttias/interview-coach.git
cd interview-coach

python3.12 -m venv backend/.venv
backend/.venv/bin/pip install -r backend/requirements.txt
(cd frontend && npm install)

cp backend/.env.example backend/.env
```

Add your Gemini API key to `backend/.env`, then run:

```bash
./start.sh
```

Open `http://localhost:5173`.

Docker and deployment configuration are also included.

## Limitations

This project is a proof of concept. AI feedback may be inaccurate, speech recognition depends on browser capabilities, and interview sessions are stored temporarily in memory.

The public demo uses Gemini and may experience cold starts or usage limits. Please use fictional or redacted information.

See [known limitations](docs/known-limitations.md) for further details.
