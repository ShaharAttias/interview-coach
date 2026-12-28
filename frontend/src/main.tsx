import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource-variable/frank-ruhl-libre";
import "@fontsource/ibm-plex-sans-hebrew/400.css";
import "@fontsource/ibm-plex-sans-hebrew/500.css";
import "@fontsource/ibm-plex-sans-hebrew/600.css";
import "./styles/tokens.css";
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
