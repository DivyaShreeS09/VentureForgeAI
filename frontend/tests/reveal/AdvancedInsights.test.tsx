import { fireEvent, render, screen } from "@testing-library/react";
import { axe } from "jest-axe";
import { describe, expect, it } from "vitest";
import { AdvancedInsights } from "../../src/components/reveal/AdvancedInsights";
import type { AdvancedInsights as AdvancedInsightsData } from "../../src/types/api";

function buildInsights(overrides: Partial<AdvancedInsightsData> = {}): AdvancedInsightsData {
  return {
    funding_readiness: {
      score: 58,
      label: "Developing — real progress, real gaps",
      explanation: "This score looks at how ready the business is to get money or start with the available resources.",
      confidence: "medium",
      factors: [
        { name: "Starting budget", value: "Good" },
        { name: "Business stage", value: "Idea" },
      ],
      interpretation: "You're at the idea stage, your stated budget fits a lean pilot but not a full launch yet, and no major open risks are currently flagged.",
      improve: "Prove real demand with a small pilot before assuming you need a bigger budget.",
    },
    historical_pattern: {
      score: 40,
      label: "Some match — limited pattern data",
      explanation: "This shows how strongly your business matches useful patterns available in the system.",
      confidence: "low",
      factors: [{ name: "Business information", value: "Medium" }],
      interpretation: "Known so far: your business type, your target customer. On top of that, the underlying pattern match is mixed.",
      improve: "Add your starting budget — this feeds directly into this signal.",
    },
    industry_signal: {
      score: 75,
      label: "Clear industry match",
      explanation: "This shows how clearly your business matches the detected industry based on your business details.",
      confidence: "high",
      factors: [{ name: "Industry match", value: "Strong" }],
      interpretation: "Your business details clearly point to one specific type of business, which makes this signal more trustworthy.",
      improve: "No action needed here — this signal is already reasonably clear for your current details.",
    },
    ...overrides,
  };
}

describe("AdvancedInsights", () => {
  it("renders nothing when there are no insights yet", () => {
    const { container } = render(<AdvancedInsights insights={null} />);
    expect(container.querySelector("#section-advanced-insights")).toBeNull();
  });

  it("renders collapsed by default with all three calibrated scores", () => {
    render(<AdvancedInsights insights={buildInsights()} />);
    const details = screen.getByText("Advanced Insights").closest("details") as HTMLDetailsElement;
    expect(details.open).toBe(false);
    expect(screen.getByText("Funding Readiness")).toBeInTheDocument();
    expect(screen.getByText("Historical Pattern Signal")).toBeInTheDocument();
    expect(screen.getByText("Industry Signal")).toBeInTheDocument();
    expect(screen.getByText("58")).toBeInTheDocument();
    expect(screen.getByText("40")).toBeInTheDocument();
    expect(screen.getByText("75")).toBeInTheDocument();
  });

  it("shows the venture-specific interpretation and factor breakdown only after the info control is activated", () => {
    render(<AdvancedInsights insights={buildInsights()} />);
    expect(screen.queryByText(/your stated budget fits a lean pilot/)).not.toBeInTheDocument();

    fireEvent.click(screen.getAllByRole("button", { name: /how was this score assessed/i })[0]);

    expect(screen.getByText(/your stated budget fits a lean pilot/)).toBeInTheDocument();
    expect(screen.getByText("Starting budget")).toBeInTheDocument();
    expect(screen.getByText("Good")).toBeInTheDocument();
    expect(screen.getByText(/Prove real demand with a small pilot/)).toBeInTheDocument();
  });

  it("gives each card a different, venture-specific interpretation rather than repeated generic text", () => {
    render(<AdvancedInsights insights={buildInsights()} />);
    for (const button of screen.getAllByRole("button", { name: /how was this score assessed/i })) {
      fireEvent.click(button);
    }
    expect(screen.getByText(/your stated budget fits a lean pilot/)).toBeInTheDocument();
    expect(screen.getByText(/the underlying pattern match is mixed/)).toBeInTheDocument();
    expect(screen.getByText(/clearly point to one specific type of business/)).toBeInTheDocument();
  });

  it("never shows technical ML jargon anywhere in the card text", () => {
    const { container } = render(<AdvancedInsights insights={buildInsights()} />);
    for (const button of screen.getAllByRole("button", { name: /how was this score assessed/i })) {
      fireEvent.click(button);
    }
    const text = (container.textContent ?? "").toLowerCase();
    for (const forbidden of ["tf-idf", "histgradientboosting", "coefficient", "feature vector", "probability calibration"]) {
      expect(text).not.toContain(forbidden);
    }
  });

  it("has no accessibility violations", async () => {
    const { container } = render(<AdvancedInsights insights={buildInsights()} />);
    expect(await axe(container)).toHaveNoViolations();
  });
});
