
export const KIND_LABEL: Record<string, string> = {
  collaboration: "Collaboration",
  research: "Research",
  supplier: "Supplier",
  venture_summary: "Venture summary",
  mentorship: "Mentorship",
  quotation: "Quotation",
  interest: "Expression of interest",
};
/** The listing kinds a role may publish, and the request kind each kind receives. */
export const PUBLISH: Record<string, string[]> = {
  founder: ["collaboration", "venture_summary"],
  collaborator: ["collaboration"],
  researcher: ["research"],
  supplier: ["supplier"],
  mentor: [],
  investor: [],
};
export const ASK: Record<string, string> = { collaboration: "collaboration", research: "research", supplier: "quotation", venture_summary: "interest" };
/** People each role usually looks for. */
export const LOOK_FOR: Record<string, string[]> = {
  founder: ["collaborator", "researcher", "mentor", "supplier"],
  collaborator: ["founder", "researcher"],
  researcher: ["founder", "collaborator"],
  mentor: ["founder"],
  investor: ["founder"],
  supplier: ["founder"],
};

export const csv = (v: string) => v.split(",").map((x) => x.trim()).filter(Boolean).slice(0, 30);
