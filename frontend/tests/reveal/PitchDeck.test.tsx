import { fireEvent, render, screen } from "@testing-library/react";
import { axe } from "jest-axe";
import { describe, expect, it } from "vitest";
import { LanguageProvider } from "../../src/context/LanguageContext";
import { PitchDeck } from "../../src/components/reveal/PitchDeck";
import type { Student3PitchSlide } from "../../src/types/api";

function renderDeck(slides: Student3PitchSlide[]) {
  return render(
    <LanguageProvider>
      <PitchDeck slides={slides} />
    </LanguageProvider>,
  );
}

const SLIDES: Student3PitchSlide[] = [
  { title: "Problem", content: ["Students near campus lack a fast, affordable juice option."], evidence_status: "deterministic assessment" },
  { title: "Solution", content: ["A fresh juice kiosk near the college gate."], evidence_status: "assumption" },
];

function makeSlides(count: number): Student3PitchSlide[] {
  return Array.from({ length: count }, (_, i) => ({
    title: `Slide ${i + 1}`,
    content: [`Content for slide ${i + 1}`],
    evidence_status: "assumption" as const,
  }));
}

describe("PitchDeck", () => {
  it("renders nothing when there are no slides", () => {
    const { container } = renderDeck([]);
    expect(container.querySelector("#section-pitch-deck")).toBeNull();
  });

  it("renders every slide's title and content lines", () => {
    renderDeck(SLIDES);
    expect(screen.getByText("Problem")).toBeInTheDocument();
    expect(screen.getByText("Solution")).toBeInTheDocument();
    expect(screen.getByText(SLIDES[0].content[0])).toBeInTheDocument();
    expect(screen.getByText(SLIDES[1].content[0])).toBeInTheDocument();
  });

  it("shows a human-readable evidence-status label, not the raw enum value", () => {
    renderDeck(SLIDES);
    expect(screen.getByText("Calculated from your inputs")).toBeInTheDocument();
    expect(screen.getByText("Assumption")).toBeInTheDocument();
  });

  it("renders as its own top-level section", () => {
    const { container } = renderDeck(SLIDES);
    expect(container.querySelector("#section-pitch-deck")).not.toBeNull();
  });

  it("has no accessibility violations", async () => {
    const { container } = renderDeck(SLIDES);
    expect(await axe(container)).toHaveNoViolations();
  });

  it("shows a compact preview of the first 4 slides for a long deck, with the rest revealed via 'View full deck'", () => {
    const slides = makeSlides(8);
    renderDeck(slides);
    expect(screen.getByText("Slide 1")).toBeInTheDocument();
    expect(screen.getByText("Slide 4")).toBeInTheDocument();
    expect(screen.queryByText("Slide 5")).not.toBeInTheDocument();
    expect(screen.queryByText("Slide 8")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /view full deck \(8 slides\)/i }));

    expect(screen.getByText("Slide 5")).toBeInTheDocument();
    expect(screen.getByText("Slide 8")).toBeInTheDocument();
  });

  it("does not show a 'view full deck' control when the whole deck already fits", () => {
    renderDeck(SLIDES);
    expect(screen.queryByRole("button", { name: /view full deck/i })).not.toBeInTheDocument();
  });

  it("Master Fix pass regression: never renders more than 8 slides, even when given a legacy/stale array longer than 8 (e.g. an analysis stored before the 8-slide redesign)", () => {
    const legacySlides = makeSlides(18);
    renderDeck(legacySlides);

    fireEvent.click(screen.getByRole("button", { name: /view full deck \(8 slides\)/i }));

    expect(screen.getByText("Slide 8")).toBeInTheDocument();
    expect(screen.queryByText("Slide 9")).not.toBeInTheDocument();
    expect(screen.queryByText("Slide 18")).not.toBeInTheDocument();
    // Exactly 8 slide cards rendered, never the legacy 18.
    expect(screen.getAllByText(/^Slide \d+$/)).toHaveLength(8);
  });

  it("renders exactly the 8 required real slide titles when given the actual current deck shape", () => {
    const requiredTitles = [
      "The Idea", "The Problem", "The Solution", "Who Will Buy",
      "How It Makes Money", "Why This Can Work", "How We Start", "What We Need Next",
    ];
    const realDeck: Student3PitchSlide[] = requiredTitles.map((title) => ({
      title, content: [`${title} content.`], evidence_status: "deterministic assessment" as const,
    }));
    renderDeck(realDeck);
    fireEvent.click(screen.getByRole("button", { name: /view full deck \(8 slides\)/i }));
    for (const title of requiredTitles) {
      expect(screen.getByText(title)).toBeInTheDocument();
    }
    expect(screen.getAllByText(/^(The Idea|The Problem|The Solution|Who Will Buy|How It Makes Money|Why This Can Work|How We Start|What We Need Next)$/)).toHaveLength(8);
  });
});
