import { render, screen, fireEvent, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { axe } from "jest-axe";
import { describe, expect, it } from "vitest";
import { LanguageProvider } from "../../src/context/LanguageContext";
import {
  CommandCapsule,
  CommandCapsuleProvider,
} from "../../src/primitives/CommandCapsule";

function renderCapsule() {
  return render(
    <LanguageProvider><MemoryRouter>
      <CommandCapsuleProvider>
        <CommandCapsule />
      </CommandCapsuleProvider>
    </MemoryRouter></LanguageProvider>,
  );
}

const open = () => fireEvent.keyDown(document, { key: "k", ctrlKey: true });

describe("CommandCapsule", () => {
  it("lists the two commands that are always available", () => {
    renderCapsule();
    open();
    const listbox = within(screen.getByRole("listbox", { name: "Search results" }));
    expect(listbox.getByText("Start a new analysis")).toBeInTheDocument();
    expect(listbox.getByText("Open a previous venture")).toBeInTheDocument();
  });

  it("closes on Escape", async () => {
    renderCapsule();
    fireEvent.keyDown(document, { key: "k", ctrlKey: true });
    expect(screen.getByRole("listbox")).toBeInTheDocument();
    fireEvent.keyDown(document, { key: "Escape" });
    // AnimatePresence keeps the exiting element mounted for its exit transition
    // before removing it — a synchronous assertion here would race that animation.
    await waitFor(() => expect(screen.queryByRole("listbox")).not.toBeInTheDocument());
  });

  it("has no accessibility violations while expanded", async () => {
    const { container } = renderCapsule();
    open();
    expect(await axe(container)).toHaveNoViolations();
  });
});
