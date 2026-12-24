import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import { StandaloneView } from "./components/StandaloneView";
import "./index.css";

const path = window.location.pathname.replace(/\/+$/, "");
const page =
  path === "/bystander" ? <StandaloneView view="bystander" /> : path === "/er" ? <StandaloneView view="er" /> : <App />;

createRoot(document.getElementById("root")!).render(<StrictMode>{page}</StrictMode>);
