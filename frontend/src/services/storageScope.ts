/** Browser storage is shared by everyone who uses this browser, so anything saved for a venture
 * (the open venture, the in-progress idea draft) is keyed by the signed-in account. Signed-out use gets its
 * own "anonymous" bucket that no account can read. The owner is set by AuthProvider. */
let owner: string | null = null;

export function setStorageOwner(userId: string | null): void {
  owner = userId;
}

export function scopedKey(base: string): string {
  return `${base}:${owner ?? "anonymous"}`;
}
