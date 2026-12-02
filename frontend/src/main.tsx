import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { createHttpClient } from "./api/client";
import { createMockClient } from "./api/mock";
import { DemoShell } from "./components/DemoShell";
import "./styles.css";

const mockMode = new URLSearchParams(window.location.search).has("mock");
const client = mockMode ? createMockClient() : createHttpClient();

const root = document.getElementById("root");
if (root === null) throw new Error("missing #root element");
createRoot(root).render(
  <StrictMode>
    <DemoShell client={client} />
  </StrictMode>,
);
