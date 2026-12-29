import { render, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { expect, it, vi } from "vitest";

import * as auth from "../../src/context/AuthContext";
import { LanguageProvider } from "../../src/context/LanguageContext";
import { HomePage } from "../../src/pages/HomePage";
import * as api from "../../src/services/api";

it("asks for nobody's home until it knows who signed in, then for their own role", async () => {
  const getHome = vi.spyOn(api, "getHome").mockResolvedValue({ role: "supplier", sections: [{ title: "Quotation requests to answer", empty: "None yet.", entries: [] }] });
  const signedIn = vi.spyOn(auth, "useAuth");
  const as = (user: unknown) => signedIn.mockReturnValue({ user } as ReturnType<typeof auth.useAuth>);
  const page = <MemoryRouter><LanguageProvider><HomePage /></LanguageProvider></MemoryRouter>;
  as(null);
  const { rerender } = render(page);
  expect(getHome).not.toHaveBeenCalled();
  as({ display_name: "Sita", roles: ["supplier"], primary_role: "supplier" });
  rerender(<MemoryRouter><LanguageProvider><HomePage /></LanguageProvider></MemoryRouter>);
  await waitFor(() => expect(getHome.mock.calls).toEqual([["supplier"]]));
});
