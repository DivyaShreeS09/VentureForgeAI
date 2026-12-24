import { render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { SystemStatusGate } from "../../src/components/status/SystemStatusOverlay";
import * as api from "../../src/services/api";

afterEach(() => vi.restoreAllMocks());

it("shows the page while the server has not answered yet", () => {
  vi.spyOn(api, "getSystemStatus").mockReturnValue(new Promise(() => {}));
  render(<SystemStatusGate>page</SystemStatusGate>);
  expect(screen.getByText("page")).toBeInTheDocument();
});

it("covers the page when the database is down", async () => {
  vi.spyOn(api, "getSystemStatus").mockResolvedValue({
    database: { ok: false, detail: "Unreachable." },
    industry_model: { ok: true },
  } as Awaited<ReturnType<typeof api.getSystemStatus>>);
  render(<SystemStatusGate>page</SystemStatusGate>);
  expect(await screen.findByRole("alert")).toHaveTextContent("Database");
  expect(screen.queryByText("page")).not.toBeInTheDocument();
});
