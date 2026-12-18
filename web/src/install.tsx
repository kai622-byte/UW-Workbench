import { createRoot } from "react-dom/client";

import { Setup } from "./setup";

document.documentElement.dataset.theme = matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
createRoot(document.getElementById("root")!).render(<Setup />);
