import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router";

import { App } from "./App";
import "./styles.css";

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
