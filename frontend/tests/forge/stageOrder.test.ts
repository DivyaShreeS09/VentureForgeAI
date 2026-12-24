import { describe, expect, it } from "vitest";
import { deriveFounderSteps, deriveStageStatuses, FOUNDER_STEPS, STAGE_ORDER } from "../../src/components/forge/stageOrder";

describe("deriveStageStatuses", () => {
  it("marks every stage upcoming before any real stage has been reported", () => {
    const statuses = deriveStageStatuses(null, false);
    expect(statuses.every((s) => s.state === "upcoming")).toBe(true);
  });

  it("marks stages before the current one done, the current one current, the rest upcoming", () => {
    const statuses = deriveStageStatuses("Scoring Your Readiness", false);
    const byLabel = Object.fromEntries(statuses.map((s) => [s.label, s.state]));
    expect(byLabel["Reading Your Idea"]).toBe("done");
    expect(byLabel["Understanding Your Industry"]).toBe("done");
    expect(byLabel["Scoring Your Readiness"]).toBe("current");
    expect(byLabel["Comparing Historical Patterns"]).toBe("upcoming");
  });

  it("marks every stage done once the run is terminal, even the last-reached one", () => {
    const statuses = deriveStageStatuses(STAGE_ORDER[STAGE_ORDER.length - 1], true);
    expect(statuses.every((s) => s.state === "done")).toBe(true);
  });

  it("never invents a stage name outside the real, fixed order", () => {
    const statuses = deriveStageStatuses("Some Unknown Stage", false);
    // An unrecognized stage (e.g. a future backend addition this file hasn't been updated for
    // yet) must never crash or fabricate a "current" stage — everything just stays upcoming.
    expect(statuses.every((s) => s.state === "upcoming")).toBe(true);
  });
});

describe("deriveFounderSteps", () => {
  it("covers every real backend stage exactly once across the 5 grouped steps, in order", () => {
    const allGroupedStages = FOUNDER_STEPS.flatMap((step) => step.stages);
    expect(allGroupedStages).toEqual(STAGE_ORDER);
  });

  it("marks every step upcoming before any real stage has been reported", () => {
    const steps = deriveFounderSteps(null, false);
    expect(steps.every((s) => s.state === "upcoming")).toBe(true);
  });

  it("marks a group current as soon as the real stage is anywhere inside it", () => {
    // "Comparing Historical Patterns" is the middle of three backend stages grouped under
    // "Looking at your money plan" — the group must read as current mid-way through it, not just
    // on its first backend stage.
    const steps = deriveFounderSteps("Comparing Historical Patterns", false);
    const byLabel = Object.fromEntries(steps.map((s) => [s.label, s.state]));
    expect(byLabel["Understanding your business"]).toBe("done");
    expect(byLabel["Looking at your money plan"]).toBe("current");
    expect(byLabel["Checking your market"]).toBe("upcoming");
  });

  it("marks every step done once the run is terminal, even the last-reached one", () => {
    const steps = deriveFounderSteps("Preparing Your Mentor Report", true);
    expect(steps.every((s) => s.state === "done")).toBe(true);
  });

  it("never invents a step as current for an unrecognized stage name", () => {
    const steps = deriveFounderSteps("Some Unknown Stage", false);
    expect(steps.every((s) => s.state === "upcoming")).toBe(true);
  });

  it("gives every group a contiguous, non-overlapping run of real stage indexes", () => {
    let expectedNextIndex = 0;
    for (const step of FOUNDER_STEPS) {
      const indexes = step.stages.map((s) => STAGE_ORDER.indexOf(s));
      expect(indexes).toEqual([...indexes].sort((a, b) => a - b));
      expect(indexes[0]).toBe(expectedNextIndex);
      expectedNextIndex = indexes[indexes.length - 1] + 1;
    }
    expect(expectedNextIndex).toBe(STAGE_ORDER.length);
  });
});
