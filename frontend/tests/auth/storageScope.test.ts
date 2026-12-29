import { beforeEach, expect, it } from "vitest";
import { scopedKey, setStorageOwner } from "../../src/services/storageScope";

beforeEach(() => setStorageOwner(null));

it("gives every account, and signed-out use, its own storage", () => {
  const signedOut = scopedKey("draft");
  setStorageOwner("user-a");
  const a = scopedKey("draft");
  setStorageOwner("user-b");
  expect(new Set([signedOut, a, scopedKey("draft")]).size).toBe(3);
});
