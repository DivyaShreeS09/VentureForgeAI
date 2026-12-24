/** The three semantic states a chip or label can show. Colours live in src/index.css as
 * `--forge-*` variables and reach components through tailwind.config.js. */
export type ForgeSemanticState = "confirmed" | "notSureYet" | "risk";
