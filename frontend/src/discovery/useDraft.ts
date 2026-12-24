import { useEffect, useState } from "react";
import { scopedKey } from "../services/storageScope";
import { EMPTY, type Draft } from "./questions";

/** An unfinished set of answers, kept in this browser until it is sent. Each venture being
 * edited has its own draft, beside the one for a new venture. */
export function useDraft(startupId?: string) {
  const key = scopedKey(`ventureforge.discovery.v4.${startupId ?? "new"}`);
  const [draft, setDraft] = useState<Draft>(() => read(key));
  const [resumed, setResumed] = useState(draft !== EMPTY);
  useEffect(() => {
    try {
      if (draft !== EMPTY) window.localStorage.setItem(key, JSON.stringify(draft));
    } catch {
      // Without storage the draft lasts as long as the page.
    }
  }, [key, draft]);
  return {
    draft,
    /** Whether a draft was already here when the page opened. */
    resumed,
    change: setDraft,
    clear: () => {
      setResumed(false);
      setDraft(EMPTY);
      try {
        window.localStorage.removeItem(key);
        if (!startupId) window.localStorage.removeItem(scopedKey(OLD));
      } catch {
        // Nothing was stored.
      }
    },
  };
}

const OLD = "ventureforge.newAnalysis.v3";

function read(key: string): Draft {
  try {
    const raw = window.localStorage.getItem(key);
    if (raw) {
      const saved = JSON.parse(raw) as Draft;
      return { ...EMPTY, ...saved, answers: { ...EMPTY.answers, ...saved.answers } };
    }
    // A draft started with the earlier questions keeps the founder's own words.
    const old = key.includes(".new:") && window.localStorage.getItem(scopedKey(OLD));
    if (old) {
      const { name = "", ideaDescription = "" } = JSON.parse(old) as { name?: string; ideaDescription?: string };
      return { ...EMPTY, name, description: ideaDescription };
    }
  } catch {
    // An unreadable draft is started again.
  }
  return EMPTY;
}
