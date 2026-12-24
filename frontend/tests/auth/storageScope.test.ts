import { beforeEach, describe, expect, it } from "vitest";
import { listHistory, recordAnalysis } from "../../src/services/localHistory";
import { setStorageOwner } from "../../src/services/storageScope";
import { makeAnalysis } from "../testUtils/analysisFixture";

describe("per-account browser storage", () => {
  beforeEach(() => {
    window.localStorage.clear();
    setStorageOwner(null);
  });

  it("keeps one account's history invisible to another account on the same browser", () => {
    setStorageOwner("user-a");
    recordAnalysis("Alice's cafe", makeAnalysis({ id: "a1" }));
    expect(listHistory().map((e) => e.name)).toEqual(["Alice's cafe"]);

    setStorageOwner("user-b");
    expect(listHistory()).toEqual([]);
    recordAnalysis("Bob's app", makeAnalysis({ id: "b1" }));

    setStorageOwner("user-a");
    expect(listHistory().map((e) => e.name)).toEqual(["Alice's cafe"]);
  });

  it("never exposes a signed-in account's history to signed-out use", () => {
    setStorageOwner("user-a");
    recordAnalysis("Private idea", makeAnalysis({ id: "a1" }));
    setStorageOwner(null);
    expect(listHistory()).toEqual([]);
  });
});
