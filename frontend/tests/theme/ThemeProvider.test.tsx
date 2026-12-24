import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";
import { ThemeToggle } from "../../src/components/layout/ThemeToggle";
import { LanguageProvider } from "../../src/context/LanguageContext";
import { ThemeProvider } from "../../src/theme/ThemeProvider";

const theme = () => document.documentElement.getAttribute("data-theme");
const show = () =>
  render(
    <LanguageProvider>
      <ThemeProvider>
        <ThemeToggle />
      </ThemeProvider>
    </LanguageProvider>,
  );

describe("ThemeProvider", () => {
  beforeEach(() => localStorage.clear());

  it("follows the device until a theme is chosen", () => {
    show();
    expect(theme()).toBe("dark");
    expect(screen.getByRole("button", { name: "Match my device" })).toHaveAttribute("aria-pressed", "true");
  });

  it("switches both ways and keeps the choice for the next visit", () => {
    const first = show();
    fireEvent.click(screen.getByRole("button", { name: "Light theme" }));
    expect(theme()).toBe("light");
    first.unmount();
    show();
    expect(theme()).toBe("light");
    fireEvent.click(screen.getByRole("button", { name: "Dark theme" }));
    expect(theme()).toBe("dark");
  });
});
