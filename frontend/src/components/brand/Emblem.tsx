/** The VentureForgeAI emblem, supplied by the owner. The stylesheet picks the platinum or the
 * obsidian picture for the theme, and the light that crosses the metal. `large` loads the full
 * picture and lets it arrive; without it the small one is used. */
export function Emblem({ className = "", large = false }: { className?: string; large?: boolean }) {
  return <span aria-hidden="true" className={`emblem ${large ? "emblem-large" : ""} ${className}`} />;
}
