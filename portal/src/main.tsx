import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router";

import { App } from "./App";
import "./styles/tokens.css";
import "./styles/base.css";
import "./styles/shell.css";
import "./styles/page.css";
import "./styles/charts.css";
import "./styles/market.css";
import "./styles/home.css";
import "./styles/offers.css";
import "./styles/forms.css";
import "./styles/settings.css";
import "./styles/previous.css";

const root = document.getElementById("root");

if (root === null) {
  throw new Error("The page has no place for the portal.");
}

createRoot(root).render(
  <StrictMode>
    <BrowserRouter basename="/business">
      <App />
    </BrowserRouter>
  </StrictMode>,
);
