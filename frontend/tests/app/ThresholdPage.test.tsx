import { render, screen, fireEvent, waitFor, act } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { axe } from "jest-axe";
import { describe, expect, it, vi } from "vitest";
import { LanguageProvider } from "../../src/context/LanguageContext";
import { ThemeProvider } from "../../src/theme/ThemeProvider";
import { ThresholdPage } from "../../src/pages/ThresholdPage";

function renderThreshold() {
  return render(
    <ThemeProvider><LanguageProvider><MemoryRouter initialEntries={["/"]}>
      <Routes>
        <Route path="/" element={<ThresholdPage />} />
        <Route path="/new/idea" element={<div>opening line screen</div>} />
      </Routes>
    </MemoryRouter></LanguageProvider></ThemeProvider>,
  );
}

describe("ThresholdPage", () => {
  it("says what the product does, with History, About, Create your venture and See how it works as its controls", () => {
    renderThreshold();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Turn ideas into real ventures");
    expect(screen.getByText("VentureForge")).toBeInTheDocument();
    expect(screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent)).toEqual([
      "From an idea to a real venture.", "Imagine", "Discover", "Validate", "Design", "Build", "Launch", "What will you forge first?",
    ]);
    // Pictures are the app's own screenshots, served from here and described.
    for (const img of document.querySelectorAll("img")) {
      expect(img.getAttribute("src")).not.toMatch(/^https?:/);
      expect(img.getAttribute("alt")).toBeTruthy();
    }
    expect(screen.queryByText(/investment-ready in minutes/i)).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: /history/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /about/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /create your venture/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "See how it works" })).toHaveAttribute("href", "#how-it-works");
  });

  it("shows all three studios and opens a screenshot at full size", () => {
    const showModal = vi.fn();
    HTMLDialogElement.prototype.showModal = showModal;
    renderThreshold();
    expect(screen.getAllByRole("heading", { level: 3 }).map((h) => h.textContent)).toEqual(["Physical spaces", "Products", "Software"]);
    fireEvent.click(screen.getAllByRole("button", { name: /Canopy Garden Café, a fictional demonstration venture(?!\. )/ })[0]!);
    expect(showModal).toHaveBeenCalledOnce();
  });

  it("links every shortcut and progress mark to a part of the page", () => {
    const { container } = renderThreshold();
    for (const link of container.querySelectorAll('a[href^="#"]')) expect(container.querySelector(link.getAttribute("href")!)).not.toBeNull();
  });

  it("stops its own movement when asked", () => {
    const { container } = renderThreshold();
    fireEvent.click(screen.getByRole("button", { name: "Pause motion" }));
    expect(container.querySelector("[data-paused]")).not.toBeNull();
    expect(screen.getByRole("button", { name: "Play motion" })).toBeInTheDocument();
  });

  it("never renders fabricated/unattributed testimonials", () => {
    // Unattributed quotes with no name or company are fabricated social
    // proof on a product with no users yet — removed rather than reworded (see
    // ThresholdPage.tsx's module docstring). Guards against them silently reappearing.
    renderThreshold();
    expect(screen.queryByText(/found the pricing model/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/told me the truth about my market size/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/gave me a plan for the next 90 days/i)).not.toBeInTheDocument();
  });

  it("navigates to the Opening Line (Discovery) after Create your venture is pressed", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    renderThreshold();
    fireEvent.click(screen.getByRole("button", { name: /create your venture/i }));
    await act(async () => {
      vi.advanceTimersByTime(300);
    });
    vi.useRealTimers();
    await waitFor(() => expect(screen.getByText("opening line screen")).toBeInTheDocument());
  });

  it("has no accessibility violations", async () => {
    const { container } = renderThreshold();
    expect(await axe(container)).toHaveNoViolations();
  });
});
