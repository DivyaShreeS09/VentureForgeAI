import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { expect, it, vi } from "vitest";
import { CapabilityList } from "../../src/components/assistant/RunDetails";
import { NextSteps } from "../../src/components/planning/NextSteps";
import { LanguageProvider } from "../../src/context/LanguageContext";
import { EMPTY } from "../../src/discovery/questions";
import * as api from "../../src/services/api";
import type { VentureGuide } from "../../src/types/api";
import { POSITION } from "../testUtils/positionFixture";

vi.mock("../../src/services/api");

const guide: VentureGuide = {
  label: "Online course", topic: null, workspaces: ["overview", "software"], answers: [],
  next_steps: [{ title: "Plan the build", why: "Turn the first version into tasks", to: "/ventures/v1/plan?tab=launch" }],
  discovery: { ...EMPTY.answers, priorities: ["build"] },
};
const wrap = (ui: React.ReactNode) => render(<MemoryRouter><LanguageProvider>{ui}</LanguageProvider></MemoryRouter>);

it("links the suggested steps and the answers behind them", () => {
  vi.mocked(api.getCheckup).mockResolvedValue({ checks: [], note: "" } as never);
  wrap(<NextSteps startupId="v1" guide={guide} />);
  expect(screen.getByRole("link", { name: /Plan the build/ })).toHaveAttribute("href", "/ventures/v1/plan?tab=launch");
  expect(screen.getByRole("link", { name: "Change my answers" })).toHaveAttribute("href", "/ventures/v1/answers");
});

it("puts what the records call for first, in the words Overview uses", async () => {
  vi.mocked(api.getCheckup).mockResolvedValue({ position: POSITION, checks: [], note: "" } as never);
  wrap(<NextSteps startupId="v1" guide={guide} />);
  const first = await screen.findByRole("link", { name: new RegExp(POSITION.next.title) });
  expect(first).toHaveAttribute("href", "/ventures/v1/plan?tab=launch");
  expect(screen.getAllByRole("listitem")[0]).toContainElement(first);
});

it("offers an online venture no example about its area, and its priority first", () => {
  const capability = (key: string) => ({ key, title: key, summary: "", available: true });
  wrap(<CapabilityList capabilities={[capability("research"), capability("design")] as never} guide={guide} onPick={() => undefined} />);
  expect(screen.queryByText(/near my location/)).toBeNull();
  expect(screen.getAllByRole("button")[0]).toHaveTextContent("Design the screens of my app.");
});
