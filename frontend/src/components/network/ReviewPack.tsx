import { useEffect, useRef, useState } from "react";
import * as api from "../../services/api";
import { useLanguage } from "../../context/LanguageContext";
import type { EvidenceItem, ReviewPack as Pack } from "../../types/workspace";
import { describeError, inr, quietButton } from "../planning/ui";
import { Loading } from "../../primitives/Workspace";

/** What a founder approved for an investor whose interest they accepted. */
export function ReviewPack({ requestId }: { requestId: string }) {
  const { t } = useLanguage();
  const [pack, setPack] = useState<Pack | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  useEffect(() => void api.getReviewPack(requestId).then(setPack, (e) => setMsg(describeError(e))), [requestId]);
  if (!pack) return msg ? <p role="alert" className="text-forge-risk">{msg}</p> : <Loading />;
  const f = pack.finance;
  const term = "text-forge-1 text-forge-text-tertiary";
  return (
    <section aria-label={t("What the founder chose to share")} className="space-y-2 rounded-forge-sm border border-forge-text/[.12] p-3">
      <h4 className="font-medium text-forge-text">{t("What the founder chose to share")}</h4>
      {f ? (
        <dl className="grid gap-x-4 gap-y-1 sm:grid-cols-2">
          <div><dt className={term}>{t("Capital needed")}</dt><dd>{inr(f.capital.total)}</dd></div>
          {f.unit_economics && <div><dt className={term}>{t("Price per sale")}</dt><dd>{inr(f.unit_economics.price_per_unit)}</dd></div>}
          {f.break_even && <div><dt className={term}>{t("Break-even")}</dt><dd>{f.break_even.available ? `${f.break_even.units_per_month} ${t("sales a month")}` : f.break_even.reason}</dd></div>}
          <div><dt className={term}>{t("Assumptions")}</dt><dd>{t("Months to ramp up")}: {f.assumptions.ramp_months}; {t("monthly growth")}: {Math.round(f.assumptions.monthly_growth * 100)}%; {t("tax rate")}: {Math.round(f.assumptions.tax_rate * 100)}%</dd></div>
          <div className="sm:col-span-2">
            <dt className={term}>{t("Where the cost figures came from")}</dt>
            <dd>{f.sources.quote} {t("supplier quotes")}, {f.sources.estimate} {t("estimates")}, {f.sources.user_entered} {t("without a stated source")}. {t("Copied on")} {new Date(f.as_of).toLocaleDateString()}.</dd>
          </div>
        </dl>
      ) : <p className="text-forge-text-secondary">{t("No financial figures were shared.")}</p>}
      {pack.evidence.length ? (
        <ul className="space-y-1">
          {pack.evidence.map((e) => <li key={e.id}><a className="underline underline-offset-4" href={api.reviewFileUrl(requestId, e.id)}>{e.filename}</a> {e.description}{e.source && ` (${e.source})`}</li>)}
        </ul>
      ) : <p className="text-forge-text-secondary">{t("No evidence files were shared.")}</p>}
      <p className={term}>{t(pack.note)}</p>
    </section>
  );
}

/** The founder chooses what accepted investors may open for one published summary. */
export function ReviewPackEditor({ listingId }: { listingId: string }) {
  const { t } = useLanguage();
  const [startup, setStartup] = useState("");
  const [files, setFiles] = useState<EvidenceItem[]>([]);
  const [finance, setFinance] = useState(false);
  const [chosen, setChosen] = useState<string[]>([]);
  const [msg, setMsg] = useState<string | null>(null);
  // A choice made before the saved pack arrives is not overwritten by it.
  const edited = useRef(false);
  useEffect(() => void api.getMyReviewPack(listingId).then((p) => {
    if (!edited.current) {
      setFinance(Boolean(p.finance));
      setChosen(p.evidence.map((e) => e.id));
    }
    setStartup(p.startup_id);
  }, (e) => setMsg(describeError(e))), [listingId]);
  useEffect(() => {
    if (startup) void api.listEvidence(startup).then((l) => setFiles(l.items), () => setFiles([]));
  }, [startup]);
  const save = async () => {
    try {
      await api.setReviewPack(listingId, finance, chosen);
      setMsg(t("Saved. Investors see this only after you accept their interest."));
    } catch (e) {
      setMsg(describeError(e));
    }
  };
  return (
    <div className="space-y-1 rounded-forge-sm border border-forge-text/[.12] p-3">
      <p className="text-forge-text-secondary">{t("Choose what an investor may open after you accept their expression of interest.")}</p>
      <label className="flex min-h-[44px] items-center gap-2"><input type="checkbox" checked={finance} onChange={(e) => { edited.current = true; setFinance(e.target.checked); }} />{t("A copy of today's finance plan figures and assumptions")}</label>
      {files.map((f) => (
        <label key={f.id} className="flex min-h-[44px] items-center gap-2">
          <input type="checkbox" checked={chosen.includes(f.id)} onChange={(e) => { edited.current = true; setChosen(e.target.checked ? [...chosen, f.id] : chosen.filter((x) => x !== f.id)); }} />
          {f.filename} {f.description && <span className="text-forge-text-tertiary">{f.description}</span>}
        </label>
      ))}
      {!files.length && <p className="text-forge-text-tertiary">{t("This venture has no evidence files yet.")}</p>}
      <div className="flex flex-wrap items-center gap-3"><button type="button" className={quietButton} onClick={save}>{t("Approve what is shared")}</button>{msg && <span role="status" className="text-forge-text-secondary">{msg}</span>}</div>
    </div>
  );
}
