import type { Position } from "../../src/types/planning";

/** Where a venture stands before anybody has been asked. */
export const POSITION: Position = {
  direction: { key: "test", title: "Test whether people will pay before building more", reasons: [{ text: "Nothing recorded shows that people want this.", basis: "calculation", link: "", detail: "" }], changes_if: "A recorded test." },
  demand: { status: "untested", title: "Nothing recorded shows that people want this", found: [], does_not_show: "Until a test is recorded, demand is an assumption." },
  money: { status: "unconfirmed", text: "₹5,00,000 is needed. How much money you have is not confirmed.", provisional: false },
  next: { title: "Ask ten people", why: "Nobody has been asked.", done_when: "Ten answers are written down.", tab: "launch", record_from: "t1" },
  then: [],
  stages: (["understand", "validate", "design", "money", "launch"] as const).map((key) => ({ key, state: key === "understand" ? "done" : "open", tab: "launch" })),
  unresolved: [{ key: "demand", text: "Nothing recorded shows that people want this.", detail: "", tab: "launch", critical: true }],
  alternatives: [],
  progress: { tasks_done: 0, tasks: 0, outcomes: 0, milestones_done: 0, milestones: 0 },
  evidence: { tests: 0, remarks: 0, files: 0, sources: 0, areas: 0 },
};
