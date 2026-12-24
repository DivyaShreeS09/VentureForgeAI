import { fireEvent, render, screen } from "@testing-library/react";
import { axe } from "jest-axe";
import { describe, expect, it } from "vitest";
import { BetterIdeas } from "../../src/components/reveal/BetterIdeas";
import type { Student3InnovationOpportunity } from "../../src/types/api";

const ITEMS: Student3InnovationOpportunity[] = [
  {
    category: "operational",
    opportunity: "Measure demand by time of day.",
    rationale: "Knowing peak hours lets you staff and stock without guessing.",
    validation_requirement: "Track sales by hour for two weeks.",
    assumptions: ["You can record sale times."],
  },
  {
    category: "defensibility",
    opportunity: "Identify which products drive repeat purchases.",
    rationale: "Repeat purchases are the real signal of product-market fit here.",
    validation_requirement: "Track repeat-customer purchase history.",
    assumptions: ["You can identify repeat customers."],
  },
];

describe("BetterIdeas", () => {
  it("renders nothing when there are no opportunities", () => {
    const { container } = render(<BetterIdeas items={[]} />);
    expect(container.querySelector("#section-better-ideas")).toBeNull();
  });

  it("renders each opportunity, its rationale, and its validation requirement", () => {
    render(<BetterIdeas items={ITEMS} />);
    expect(screen.getByText(ITEMS[0].opportunity)).toBeInTheDocument();
    expect(screen.getByText(ITEMS[0].rationale)).toBeInTheDocument();
    expect(screen.getByText(new RegExp(ITEMS[0].validation_requirement))).toBeInTheDocument();
    expect(screen.getByText(ITEMS[1].opportunity)).toBeInTheDocument();
  });

  it("shows a human-readable category label", () => {
    render(<BetterIdeas items={ITEMS} />);
    expect(screen.getByText("Operational improvement")).toBeInTheDocument();
    expect(screen.getByText("Why customers stay")).toBeInTheDocument();
  });

  it("has no accessibility violations", async () => {
    const { container } = render(<BetterIdeas items={ITEMS} />);
    expect(await axe(container)).toHaveNoViolations();
  });

  it("frames the section as validation-focused for an idea-stage founder", () => {
    render(<BetterIdeas items={ITEMS} currentStageLabel="Idea" />);
    expect(screen.getByText(/worth testing before you invest more/i)).toBeInTheDocument();
  });

  it("frames the section as improvement-focused, never validation language, for a Growing venture", () => {
    render(<BetterIdeas items={ITEMS} currentStageLabel="Growing" />);
    expect(screen.getByText(/help your existing business work better/i)).toBeInTheDocument();
    expect(screen.queryByText(/worth testing before you invest more/i)).not.toBeInTheDocument();
  });

  it("shows only the top 3 ideas up front for a longer list, revealing the rest via Show more", () => {
    const items = Array.from({ length: 5 }, (_, i) => ({ ...ITEMS[0], opportunity: `Idea ${i + 1}` }));
    render(<BetterIdeas items={items} />);
    expect(screen.getByText("Idea 1")).toBeInTheDocument();
    expect(screen.getByText("Idea 3")).toBeInTheDocument();
    expect(screen.queryByText("Idea 4")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /show 2 more ideas/i }));
    expect(screen.getByText("Idea 4")).toBeInTheDocument();
    expect(screen.getByText("Idea 5")).toBeInTheDocument();
  });
});
