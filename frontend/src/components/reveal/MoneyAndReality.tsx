import type { Analysis, MarketIntelligence } from "../../types/api";
import { RevenueScenarios } from "./RevenueScenarios";

/** An editable calculator for recurring, per-customer revenue. `price_per_customer_usd` is a
 * legacy name: the amount is in the founder's chosen currency. */
export function MoneyAndReality({
  analysisId,
  revenueEstimate,
  currency,
  onSaved,
}: {
  analysisId: string;
  revenueEstimate: Analysis["revenue_estimate"];
  marketIntelligence: MarketIntelligence | null;
  currency: string | null;
  onSaved: (updated: Analysis) => void;
}) {
  if (!revenueEstimate?.scenarios) return null;

  return (
    <section id="section-money" className="mx-auto w-full max-w-[1100px] scroll-mt-16 px-6 py-8 forge-sm:px-10">
      <p className="forge-eyebrow text-forge-gold">Detailed Revenue Calculator</p>
      <h2 className="forge-section-title mt-3 max-w-[32ch] text-balance font-forge-sans text-forge-5 font-bold leading-[1.25]">
        A recurring, per-customer revenue model — editable, for anyone who wants the numbers
      </h2>
      <p className="forge-muted mt-2 text-forge-1">
        This model assumes recurring, per-customer pricing — it's a good fit for a subscription
        business, less so for a one-time-purchase or physical product.
      </p>

      <div className="mt-6">
        <RevenueScenarios analysisId={analysisId} revenueEstimate={revenueEstimate} currency={currency} onSaved={onSaved} />
      </div>
    </section>
  );
}
