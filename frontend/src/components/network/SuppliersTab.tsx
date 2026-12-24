import { useEffect, useState } from "react";
import * as api from "../../services/api";
import { useLanguage } from "../../context/LanguageContext";
import type { SavedSupplier } from "../../types/network";
import { describeError, inputClass, quietButton } from "../planning/ui";

/** Supplier listings the person saved, each with a private note. */
export function SuppliersTab() {
  const { t } = useLanguage();
  const [rows, setRows] = useState<SavedSupplier[] | null>(null);
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [msg, setMsg] = useState<string | null>(null);
  const show = (next: SavedSupplier[]) => {
    setRows(next);
    // A late answer must not replace a note the person is typing.
    setNotes((typed) => Object.fromEntries(next.map((r) => [r.listing_id, typed[r.listing_id] ?? r.note])));
  };
  useEffect(() => void api.savedSuppliers().then(show, (e) => setMsg(describeError(e))), []);
  const run = async (work: () => Promise<SavedSupplier[]>, done: string) => {
    try {
      show(await work());
      setMsg(t(done));
    } catch (e) {
      setMsg(describeError(e));
    }
  };
  return (
    <section aria-label={t("Saved suppliers")} className="space-y-3">
      {msg && <p role="status" className="text-forge-2 text-forge-text-secondary">{msg}</p>}
      {rows?.length === 0 && <p className="text-forge-2 text-forge-text-secondary">{t("No saved suppliers. Open Discover and choose Save on a supplier listing.")}</p>}
      <ul className="space-y-2">
        {rows?.map((r) => (
          <li key={r.listing_id} className="space-y-2 rounded-forge-lg metal-panel p-4 text-forge-2">
            {r.listing ? (
              <>
                <p><strong>{r.listing.title}</strong> · {r.listing.owner.name}{r.listing.location && ` · ${r.listing.location}`}</p>
                <p className="text-forge-text-secondary">{r.listing.summary}</p>
                <p className="text-forge-1 text-forge-text-tertiary">{t(r.listing.verification)}</p>
              </>
            ) : <p className="text-forge-text-secondary">{t("This listing is no longer available.")}</p>}
            <div className="flex flex-wrap items-end gap-2">
              {r.listing && (
                <>
                  <label className="grow text-forge-1 text-forge-text-secondary">{t("Your private note")}
                    <input className={inputClass} maxLength={300} value={notes[r.listing_id] ?? ""} onChange={(e) => setNotes({ ...notes, [r.listing_id]: e.target.value })} />
                  </label>
                  <button type="button" className={quietButton} disabled={(notes[r.listing_id] ?? "") === r.note} onClick={() => run(() => api.saveSupplier(r.listing_id, notes[r.listing_id]), "Saved.")}>{t("Save note")}</button>
                </>
              )}
              <button type="button" className={quietButton} onClick={() => run(() => api.removeSupplier(r.listing_id), "Removed.")}>{t("Remove")}</button>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}
