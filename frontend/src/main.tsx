import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource-variable/assistant";
import "@fontsource-variable/frank-ruhl-libre";
import "./styles/base.css";
import "./styles/setup.css";
import "./styles/interview.css";
import "./styles/report.css";
import { App } from "./App";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
