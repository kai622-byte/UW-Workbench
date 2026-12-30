import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";

import { api, type SubmissionDetail } from "@/lib/api";

import { DRAFTS_TOPIC } from "./drafts";

vi.mock("@/lib/auth", () => ({ useAuth: () => ({ user: { permissions: [] } }) }));

it("says what the optional greeting and closing cost before a person chooses them", async () => {
  vi.spyOn(api, "ask").mockResolvedValue({ items: [], missing: [] });
  vi.spyOn(api, "drafts").mockResolvedValue({
    drafts: [], model_configured: true,
    templates: [{ value: "missing_information", label: "Request information" }, { value: "follow_up", label: "Follow up" }],
  });
  const write = vi.spyOn(api, "writeDraft");
  const Panel = DRAFTS_TOPIC.content;
  render(<QueryClientProvider client={new QueryClient()}>
    <Panel submission={{ id: "s1" } as SubmissionDetail} can={action => action === "copy_draft"} onChanged={vi.fn()} />
  </QueryClientProvider>);
  await userEvent.selectOptions(await screen.findByRole("combobox"), "follow_up");
  expect(screen.getByRole("checkbox", { name: "Use AI for the greeting and closing (paid, about 2 cents)" })).not.toBeChecked();
  expect(write).not.toHaveBeenCalled();
});
