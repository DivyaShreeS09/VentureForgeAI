/** Opens one of a venture's workspaces as a person does: from the sidebar on a wide screen, or from
 * the workspace tabs (and the switch inside that workspace) on a phone. */
const PHONE = {
  Overview: ["Overview"], Blueprint: ["Overview", "Business blueprint"],
  Location: ["Research", "Market & location"], Research: ["Research"],
  "Physical (3D)": ["Design studio", "A physical space"], Product: ["Design studio", "A physical product"],
  Software: ["Design studio", "A software product"],
  Finance: ["Finance"], Procurement: ["Finance", "Procurement"], "Launch plan": ["Launch plan"],
};

export async function openPlace(page, name) {
  if (page.viewportSize().width < 1024) {
    const [tab, part] = PHONE[name];
    await page.getByRole("tab", { name: tab, exact: true }).click();
    if (part) await page.getByRole("button", { name: part, exact: true }).click();
    return;
  }
  // The sidebar first shows the venture opened before; wait until it shows this one.
  const venture = new URL(page.url()).pathname.split("/")[2];
  await page.locator(`nav a[href*="/ventures/${venture}/"]`).first().waitFor();
  const link = page.getByRole("link", { name, exact: true });
  const studios = page.getByRole("button", { name: "Design studios", exact: true });
  await studios.waitFor();
  if (["Physical (3D)", "Product", "Software"].includes(name) && (await studios.getAttribute("aria-expanded")) === "false") await studios.click();
  await link.first().click();
}
