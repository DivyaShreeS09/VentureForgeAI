import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { axe } from "jest-axe";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { LanguageProvider } from "../src/context/LanguageContext";
import { EMPTY, QUESTIONS, clean, toggled } from "../src/discovery/questions";
import { IdeaSubmissionPage } from "../src/pages/IdeaSubmissionPage";
import * as api from "../src/services/api";

const show = (path = "/new") =>
  render(
    <MemoryRouter initialEntries={[path]}>
      <LanguageProvider>
        <Routes>
          <Route path="/new" element={<IdeaSubmissionPage />} />
          <Route path="/ventures/:startupId/answers" element={<IdeaSubmissionPage />} />
          <Route path="*" element={<p>left</p>} />
        </Routes>
      </LanguageProvider>
    </MemoryRouter>,
  );
const press = (name: string | RegExp) => fireEvent.click(screen.getByRole("button", { name }));
const one = (name: string) => fireEvent.click(screen.getByRole("radio", { name }));
const many = (name: string) => fireEvent.click(screen.getByRole("checkbox", { name }));
const question = (i: number) => screen.findByRole("heading", { level: 1, name: QUESTIONS[i] });
const goTo = async (step: number) => { for (let i = 0; i < step; i++) { await question(i); press("Skip"); } };

describe("discovery", () => {
  beforeEach(() => {
    window.localStorage.clear();
    window.scrollTo = vi.fn();
    vi.restoreAllMocks();
    vi.spyOn(api, "understandIdea").mockResolvedValue({ label: null, workspaces: [], reach: "", suppliers: "" });
  });

  it("asks exactly seven questions, any of which can be skipped, then shows a summary", async () => {
    show();
    for (let i = 0; i < 7; i++) {
      await question(i);
      expect(screen.getByText(`Question ${i + 1} of 7`)).toBeInTheDocument();
      press("Skip");
    }
    expect(await screen.findByRole("heading", { level: 1, name: "Is this right?" })).toBeInTheDocument();
    expect(screen.getAllByText("Still open").length).toBeGreaterThan(5);
  });

  it("reveals a place for physical ventures and a market for online ones", async () => {
    show();
    await goTo(3);
    await question(3);
    expect(screen.queryByText("Where will it be?")).toBeNull();
    many("Entirely online");
    expect(screen.queryByText("Where will it be?")).toBeNull();
    expect(screen.getByText("Which market will you reach?")).toBeInTheDocument();
    many("Hybrid: online and physical");
    expect(screen.getByRole("checkbox", { name: "Entirely online" })).not.toBeChecked();
    expect(screen.getByText("Where will it be?")).toBeInTheDocument();
    expect(screen.getByText("Which market will you reach?")).toBeInTheDocument();
    one("Comparing multiple locations");
    press("Add another place");
    expect(screen.getAllByPlaceholderText("City, locality, address or PIN code")).toHaveLength(2);
  });

  it("keeps answers when going back and after leaving the page", async () => {
    const first = show();
    await question(0);
    one("A combination of these");
    many("A physical product");
    press("Continue");
    await question(1);
    one("Validating my idea");
    press("Back");
    await question(0);
    expect(screen.getByRole("checkbox", { name: "A physical product" })).toBeChecked();
    first.unmount();
    show();
    // Two questions are answered, so it carries on at the third.
    await question(2);
    press("Back");
    await question(1);
    expect(screen.getByRole("radio", { name: "Validating my idea" })).toBeChecked();
  });

  it("asks a range again when the currency changes, and never turns an open budget into zero", async () => {
    show();
    await goTo(4);
    await question(4);
    one("₹50,000 – ₹2 lakh");
    fireEvent.change(screen.getByLabelText("Currency"), { target: { value: "USD" } });
    expect(screen.getAllByRole("radio").every((r) => r.getAttribute("aria-checked") === "false")).toBe(true);
    one("Enter a specific amount");
    press("Continue");
    expect(screen.getByRole("alert")).toHaveTextContent("Enter the amount");
    one("Not sure: help me estimate");
    press("Continue");
    await question(5);
  });

  it("returns to the summary after one answer is edited, then creates the venture", async () => {
    const create = vi.spyOn(api, "createStartup").mockResolvedValue({ id: "v1" } as never);
    show();
    await question(0);
    one("A service-based business");
    press("Continue");
    for (let i = 1; i < 7; i++) { await question(i); press("Skip"); }
    await screen.findByRole("heading", { level: 1, name: "Is this right?" });
    press("Edit: Stage");
    await question(1);
    one("Already operating");
    press("Continue");
    await screen.findByRole("heading", { level: 1, name: "Is this right?" });
    press("Create my blueprint");
    await waitFor(() => expect(create).toHaveBeenCalledOnce());
    const sent = create.mock.calls[0][0];
    expect(sent.market_evidence?.discovery).toMatchObject({ venture_type: "service", stage: "operating", has_idea: false, budget: null });
    expect(sent.description).toContain("A service-based business");
  });

  it("opens a saved venture's answers and saves the change", async () => {
    vi.spyOn(api, "getStartup").mockResolvedValue({
      id: "v1", name: "Kelp", description: "Seaweed packaging for exporters.",
      market_evidence: { discovery: { ...EMPTY.answers, venture_type: "physical_product", stage: "idea" } },
    } as never);
    const update = vi.spyOn(api, "updateStartup").mockResolvedValue({} as never);
    show("/ventures/v1/answers");
    expect(await screen.findByDisplayValue("Kelp")).toBeInTheDocument();
    press("Edit: Stage");
    await question(1);
    one("Building a prototype or MVP");
    press("Continue");
    await screen.findByRole("heading", { level: 1, name: "Is this right?" });
    press("Save my answers");
    await waitFor(() => expect(update).toHaveBeenCalledOnce());
    expect(update.mock.calls[0][3]).toMatchObject({ venture_type: "physical_product", stage: "building" });
  });

  it("has no accessibility violations on a full step", async () => {
    const { container } = show();
    await goTo(4);
    await question(4);
    await act(async () => undefined);
    expect(await axe(container)).toHaveNoViolations();
  });
});

describe("answers", () => {
  it("lets an open answer stand alone", () => {
    expect(toggled(["consumers", "education"], "unsure")).toEqual(["unsure"]);
    expect(toggled(["nothing"], "team")).toEqual(["team"]);
    expect(toggled(["online", "partners"], "premises")).toEqual(["partners", "premises"]);
  });

  it("drops details of a question that is no longer asked", () => {
    const answers = { ...EMPTY.answers, operating: ["online"], location_need: "in_mind", locations: [{ label: "Pune" }] };
    expect(clean({ ...EMPTY, answers })).toMatchObject({ location_need: null, locations: [] });
  });
});
