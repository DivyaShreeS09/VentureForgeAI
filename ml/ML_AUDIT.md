# Final ML Audit

One complete audit of every ML/retrieval component in the
system, before the architecture is permanently frozen.

## Industry Classifier

- **Purpose**: predict a startup's industry (7 classes) from name+description.
- **Training data**: 3-source YC merge, 7,227 cleaned rows, 140-row gold holdout (see
  `ml/MODEL_CARDS.md` for full provenance).
- **Evaluation protocol**: stratified train/test + 5-fold CV for model selection + independent
  gold set, never touched during training.
- **Metrics**: test macro F1 0.769, gold macro F1 0.780, top-2 accuracy 0.960, ECE 0.137.
- **Limitations**: YC-only population; b2b/consumer confusion; small education/real-estate classes.
- **Production usage**: `backend/app/ml/predictor.py`, feeds `venture_positioning`/`model_category`
  throughout the mentor pipeline (industry-flavored knowledge packs, GTM vocab, retrieval reranking).
- **Unused components**: `industry_classifier/v1` (synthetic bootstrap corpus, 100% "accuracy" —
  not representative of anything real) and `industry_classifier/v2` (superseded by v3 on every CV/
  test/gold metric) — both dead weight, removed.
- **Technical debt**: no artifact-size tracking in metadata (unlike success_predictor); DistilBERT
  fine-tuning was evaluated as infeasible on this hardware (documented, not attempted) and remains
  a legitimate future option if hardware constraints ever lift — out of scope now that the ML
  architecture is frozen.

## Success Predictor

- **Purpose**: "Historical Pattern Signal" comparing submitted metrics against historical outcome
  patterns — never a prediction about this specific idea.
- **Training data**: 13,334-row resolved Crunchbase outcome set (see `ml/MODEL_CARDS.md`).
- **Evaluation protocol**: stratified train/test, RepeatedStratifiedKFold CV for model selection,
  leakage-checked, overfitting-gap-checked, learning curve, permutation importance, subgroup
  fairness metrics.
- **Metrics**: test ROC-AUC 0.855, MCC 0.546, Cohen's Kappa 0.545, ECE 0.019.
- **Limitations**: funding-history features carry timing bias; no free-text pitch input.
- **Production usage**: `backend/app/ml/success_predictor.py`, surfaced as "Historical Pattern
  Signal" (never Success/Failure) in the stored analysis and no longer shown in the interface, explicitly excluded from `biggest_risk`/top-action-list framing.
- **Unused components**: `success_predictor/_smoke_test` artifact — a fixture used only by
  `ml/tests`, not a real candidate; kept (test dependency), documented so it's not mistaken for a
  second production candidate.
- **Technical debt**: none identified this pass — this model's metadata/governance is the most
  complete of the three (artifact size, full calibration comparison, subgroup metrics all present).

## Venture Retrieval

- **Purpose**: real-company nearest-neighbor search over a merged 7,668-row corpus.
- **Training data**: not trained — a fitted, frozen sentence-transformer embedding index (see
  `ml/MODEL_CARDS.md`).
- **Evaluation protocol**: leave-one-out same-industry agreement (honest proxy, no fabricated
  ground truth).
- **Metrics**: Precision@1 0.737, MRR 0.824, NDCG@5 0.851 (internal v2 artifact, exposed as v1).
- **Limitations**: proxy metric measures industry-coherence, not verified competitor relevance;
  90.1%/85.5% country/funding-stage coverage (not 100%).
- **Production usage**: `backend/app/ml/venture_retrieval.py`, feeds `startup_benchmark.py`,
  `founder_intelligence.py`'s feature-gap/investor-intelligence sections, and
  `go_to_market_intelligence.py`'s customer-acquisition-channel/objection fields.
- **Unused components**: none — v1 corpus artifact kept intentionally as the most recent rollback
  candidate (promoted from v1→v2 only last sprint); this is a deliberate, disclosed exception to
  the "delete dead experiments" rule given how recently the promotion happened.
- **Technical debt**: the `_dedupe_robustly` near-duplicate check is O(candidates²) within each
  inverted-index bucket — fine at this corpus size (7,668 rows), would need revisiting only if the
  corpus grew an order of magnitude larger, which is out of scope now that the corpus is frozen.

## Comparative Intelligence (`app.ml.venture_retrieval.build_comparative_intelligence`)

- **Purpose**: deterministic aggregation over already-retrieved real neighbors (industry
  positioning, shared terminology, geography, funding-stage pattern) — no LLM, no new inference.
- **Training data**: none — pure aggregation logic over retrieval output.
- **Evaluation protocol**: unit-tested directly (`test_venture_retrieval.py`), no separate metric
  suite needed since it performs no prediction.
- **Limitations**: `common_pricing_model`/`common_deployment_strategy`/`common_go_to_market_motion`
  remain permanently unsupported — the corpus structurally has no data for them, disclosed
  explicitly rather than guessed.
- **Production usage**: feeds `founder_report.py`'s comparative-pattern-summary and
  `startup_benchmark.py` directly.
- **Technical debt**: none identified.

## Knowledge Audit (`app.analysis.knowledge_audit`)

- **Purpose**: classifies every founder_report tagged item's knowledge source (retrieved_evidence /
  deterministic_reasoning / ai_reasoning / startup_knowledge / unsupported_generic_advice) and
  reports category coverage — an audit tool, not a predictive model.
- **Training data**: none — deterministic path-matching against this pipeline's own known
  architecture.
- **Evaluation protocol**: unit-tested (`test_knowledge_audit.py`); real numbers verified via a live
  Smart Canteen run each sprint.
- **Metrics**: last measured — 61.3% deterministic reasoning, 38.1% startup knowledge, 0.6%
  retrieved evidence, 0% unsupported, 0% AI reasoning (honestly reported, not assumed).
- **Limitations**: `possible_contradictions` (in the related `consistency_audit` module) has a
  documented false-positive class (complementary problem/solution sentence pairs flagged as if
  disagreeing).
- **Production usage**: attached to every `mentor_result` as `knowledge_audit`.
- **Technical debt**: none identified this pass.

## Unused / Exploratory-Only Component: Survival Model

- **Purpose**: Cox Proportional Hazards survival analysis (Track 2 of the success-predictor upgrade
  pass) — models time-to-outcome rather than a binary success/failure classification.
- **Status**: training code and tests only. No trained artifact is in the repository (the
  concordance index once reported in `ml/models/survival_model/v1/metadata.json` cannot be
  reproduced from this tree), and it is explicitly documented in `ml/DATASETS.md` as
  "an honest, exploratory diagnostic" — **never wired into any backend/frontend production path**
  (confirmed: zero references to `survival_model`/`survival_analysis` anywhere in `backend/app/`).
- **Decision this sprint**: keep the artifact and its documentation (real, small, informative
  research output) but explicitly flag it here as unused — matches this sprint's "document unused
  components" requirement rather than silently deleting a real trained model with a legitimate
  scientific rationale.

## Founder Intelligence Inputs

- **Purpose**: not itself an ML model — a re-projection of already-computed signals (funding
  rubric, venture_signals, capability_library, regulatory_context, industry knowledge packs,
  retrieval comparative intelligence) into founder-facing coaching content.
- **Training data**: N/A (deterministic reasoning over other components' outputs).
- **Evaluation protocol**: unit-tested per function (`test_founder_intelligence.py`, 24+ tests
  including genericness-regression tests).
- **Limitations**: entirely dependent on the quality of its inputs — a weakness in the industry
  classifier or retrieval corpus propagates here, not a separate failure mode.
- **Production usage**: `critical_blind_spots`, `investor_questions`, `founder_challenge_mode`,
  `moat_intelligence`, `feature_gap_vs_market`, `funding_stage_ladder`, `founder_iq_report`,
  `investor_intelligence`, `explainability_index`.
- **Technical debt**: none identified — this module was the most recently audited/tested prior to
  this sprint.

## Re-check, 2026-12-18

- The three committed models (industry classifier v3, success predictor v1, customer segmentation)
  load, and each has a consumer: `analysis/nodes.py` calls `predict_industry`, `predict_success`
  and the segmentation step. Nothing else in the application loads a model.
- Training data, gold holdouts and processed sets are not in the repository (`ml/data` holds only
  placeholders), so none of the metrics above could be reproduced here. They are the numbers
  recorded when the models were trained, not re-measured.
- Four hand-written descriptions went through the industry classifier as a smoke test: three
  looked sensible, and a freelancer marketplace came back as "consumer" at 0.49 confidence, the
  business-to-business confusion already listed above. This is not an evaluation.
- No model was retrained: without the original data a retrain could not be compared against the
  recorded results or a simple baseline, and a new dataset was not sourced. Redundant models were
  not removed: all three have a consumer.
- The success predictor's inputs are funding-history features from Crunchbase, so it says nothing
  about a founder's own idea; the application already labels it "Historical Pattern Signal".

## Reproduction and baseline, 2026-12-18

**Customer segmentation: reproduced.** UCI Online Retail (CC BY 4.0, 541,909 rows, downloaded
without credentials from the UCI repository and converted to CSV outside the repository) was run
through `train_customer_segmentation_artifact`. The selected model (k-means, 2 clusters) and
every recorded metric match the committed artifact exactly (silhouette 0.4329, Davies-Bouldin
0.8898, Calinski-Harabasz 4548.3, stability ARI 0.987 over 4,338 customers). A hand-applied rule
(quartile scores of recency, frequency and spend summed into three tiers,
`ml/src/evaluation/segmentation_baseline.py`) scores silhouette 0.2819, Davies-Bouldin 1.1635
and Calinski-Harabasz 3287.5 on the same features, so clustering separates customers better than
the rule. There are no ground-truth segments: these are internal cluster-quality measures, not
proof that the segments are commercially meaningful. Runtime assignment still uses the
deterministic fallback because the product collects no customer-level transactions, so this
model does not change what a user sees.

**Industry classifier and success predictor: not retrained, and why.**
- Their training sets came from Kaggle, which needs an account token that is not present. The
  YC company list is also published as an unofficial JSON mirror (`yc-oss/api`), but that
  repository states no licence, and this project already rejected another dataset for exactly
  that reason, so it was not used.
- Without the gold holdout and the original split, a retrain could not be compared with the
  recorded metrics, so their metrics stay "as recorded when trained".
- Both already handle uncertainty at inference: the industry predictor reports no-vocabulary,
  low-confidence and ambiguous cases and an abstention threshold stored with the artifact, and
  the success predictor is shown only as a "Historical Pattern Signal".
- No openly licensed dataset of Indian startups suited to either task was found or evaluated in
  this pass. Indian business conditions therefore enter through the offline OpenStreetMap
  geography and the user's own figures, not through a trained model.

**Where numbers come from instead of a model.** Finance (break-even, cash flow, capital needed)
is fixed arithmetic on the user's inputs, and the assistant is blocked from running a
calculation on numbers the user did not supply. Nothing in this pass added a model that
predicts revenue, demand or success.

## Indian-data search and decision on unsupported predictions, 2026-12-19

Sources inspected for a labelled outcome dataset suitable for Indian ventures:

- **Udyam (MSME) registrations on data.gov.in**, listed with the Open Government Licence – India: district and sector counts of self-registered enterprises. The metadata describes validated-at-registration, self-reported records; it holds no survival, growth or funding outcome, so no model can be trained on it. It is usable only as context counts (how many registered enterprises a district has), which the application does not currently use.
- **World Bank Enterprise Surveys, India 2022** (catalogue 6500 and the 2014/2022 panel, 6494): firm-level survey microdata with a 61.8% response rate. The microdata library requires registration and its terms are not reproduced in the pages inspected, so licence and redistribution were not established and nothing was downloaded. It is a survey of existing formal firms, not of ventures with outcomes.
- RBI, MoSPI and World Bank open indicators are macro series; none labels venture outcomes.

Result: no freely licensed, outcome-labelled dataset for Indian ventures was found. Consequences recorded in the application:

- The success predictor stays trained on the CDLA-Sharing-1.0 Crunchbase export (venture-funded companies, mostly US). Its "Historical Pattern Signal" text now says so, says it has not been validated for Indian or bootstrapped businesses, and says it is not a probability of success for the venture. It remains a low-weight supporting signal with its applicability gate, never a headline.
- The industry classifier is trained on public Y Combinator directory exports (see `MODEL_CARDS.md`); the same population limit applies and its confidence and abstention handling are unchanged.
- No new model was trained and no result was claimed from data that was not reproduced.

## Indian outcome data: sources inspected 2026-12-19

The industry and success models stay as documented above; neither is retrained. Two Indian
sources were opened and their access terms read:

| Source | What it holds | Finding |
|---|---|---|
| Registrars of Companies company master data, Open Government Data Platform (data.gov.in) | Registered companies: registration date, state, capital, status | Page states GODL-India licence. Download needs a free portal login and API key; no key was used. Status is a snapshot, so a survival label would be right-censored and covers formal companies only, not cafes, shops or workshops. |
| NSS 73rd round, unincorporated non-agricultural enterprises (microdata.gov.in) | Cross-sectional survey of small enterprises | Download needs a free account. No outcome label, so it supports benchmarks, not prediction. Licence text not found. |

Registration counts are not success labels and were not used. Until someone with a portal
account supplies the master-data files, the success signal remains a historical pattern from
venture-funded companies. The applicability gate already marks it limited for physical,
location-based businesses, and the Indian physical-business plan uses deterministic
calculations and mapped evidence instead.

Next acceptance step for this work: register a free data.gov.in account, download the
state-wise master data, then train a survival model with an age-based split against a
"struck off within N years" baseline. Do not treat it as complete before that evaluation.
