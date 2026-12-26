import { useEffect, useState, type ReactNode, type RefObject } from "react";
import { Link } from "react-router-dom";
import { useLanguage } from "../../context/LanguageContext";
import { Icon, type IconName } from "../../primitives/Icon";
import { Preview, type Crop } from "../brand/Preview";

interface Stage { id: string; icon: IconName; title: string; text: string; points: string[]; preview?: string; caption?: string; crop?: Crop; at: string; side: "left" | "right" }

/** `at` places each stage on the two-column grid of wide screens, where neighbours overlap by half. */
const STAGES: Stage[] = [
  { id: "imagine", icon: "spark", title: "Imagine", text: "Start with a thought, a problem or an opportunity. Seven questions, answered by choosing, turn it into a structured venture.", points: ["What you are building", "Stage", "Customers", "How it runs", "Resources", "Priorities", "Goals"], preview: "discovery", caption: "The discovery questions", crop: [0.155, 0.085, 0.69, "aspect-[4/3]"], at: "lg:row-[1/3]", side: "right" },
  { id: "discover", icon: "location", title: "Discover", text: "Map competitors, customer sources and transport around any address, compare commercial areas side by side, and choose a location on evidence, with its source and date.", points: ["Market research", "Customers", "Locations", "Competitors"], preview: "location", caption: "Canopy Garden Café, a fictional demonstration venture. The businesses on the map are real records. Map © OpenStreetMap contributors.", crop: [0.166, 0.085, 0.824, "aspect-[3/2]"], at: "lg:row-[2/4]", side: "left" },
  { id: "validate", icon: "finance", title: "Validate", text: "Capital, break-even and cash flow in three scenarios, calculated from the figures you enter and never guessed.", points: ["Startup costs", "Capital needed", "Break-even", "Scenarios"], preview: "finance", caption: "CareQueue Clinic Scheduling, a fictional demonstration venture. The figures are illustrative.", crop: [0.162, 0.14, 0.834, "aspect-[5/3]"], at: "lg:row-[3/5]", side: "right" },
  { id: "studios", icon: "design", title: "Design", text: "Bring your venture to life in virtual space. Three editors, one venture: use whichever of them fits what you are making.", points: ["Physical spaces", "Products", "Software"], at: "lg:row-[4/6]", side: "left" },
];
const STUDIOS = [
  { name: "space", title: "Physical spaces", text: "Lay out an office, a shop or a workshop to scale, walk through it, and price what is in it.", caption: "Canopy Garden Café, a fictional demonstration venture", crop: [0.252, 0.21, 0.52, "aspect-[4/3]"] as Crop, at: "lg:row-[5/7]", side: "right" },
  { name: "product", title: "Products", text: "Build a concept from connected parts, try materials and variants, and list the components.", caption: "TerraTier Indoor Garden, a fictional demonstration venture", crop: [0.315, 0.235, 0.4, "aspect-square"] as Crop, at: "lg:row-[6/8] lg:-mt-52", side: "left" },
  { name: "software", title: "Software", text: "Arrange screens, link them into a clickable prototype, and plan the build.", caption: "CareQueue Clinic Scheduling, a fictional demonstration venture", crop: [0.252, 0.25, 0.52, "aspect-[5/4]"] as Crop, at: "lg:row-[7/9]", side: "right" },
] as const;
const LATER: Stage[] = [
  { id: "build", icon: "procurement", title: "Build", text: "Compare buying, renting and quotations item by item. What you approve flows into the finance plan.", points: ["Procurement", "Resources", "Suppliers", "Finance"], preview: "procurement", caption: "Canopy Garden Café, a fictional demonstration venture. The prices are illustrative.", crop: [0.166, 0.155, 0.824, "aspect-[8/5]"], at: "lg:row-[8/10]", side: "left" },
  { id: "launch", icon: "execution", title: "Launch", text: "Give tasks owners and dates, follow what is blocked, and bring in mentors, suppliers and collaborators.", points: ["Tasks", "Milestones", "Collaboration", "Progress"], preview: "launch", caption: "Huskform Compostable Packaging, a fictional demonstration venture", crop: [0.166, 0.115, 0.826, "aspect-[3/2]"], at: "lg:row-[9/11]", side: "right" },
];
const RAIL = [...STAGES, ...LATER];

const cell = (at: string, side: "left" | "right") => `journey-cell journey-${side} ${at} ${side === "left" ? "lg:col-start-1" : "lg:col-start-3"}`;

function StageCell({ stage, index, children }: { stage: Stage; index: number; children?: ReactNode }) {
  const { t } = useLanguage();
  return (
    <section id={stage.id} aria-labelledby={`${stage.id}-title`} className={cell(stage.at, stage.side)}>
      <span data-node data-stage={index} aria-hidden="true" className="node">{`0${index + 1}`}</span>
      <div className="reveal">
        <div className="flex items-start gap-5">
          <span aria-hidden="true" className="stage-seat hidden sm:grid"><Icon name={stage.icon} className="h-7 w-7" /></span>
          <div className="min-w-0">
            <h2 id={`${stage.id}-title`} className="text-[clamp(1.6rem,2.3vw,2.25rem)] font-semibold leading-tight tracking-tight text-forge-gold">{t(stage.title)}</h2>
            <p className="mt-2 max-w-[34rem] text-pretty text-forge-2 leading-relaxed text-forge-text-secondary">{t(stage.text)}</p>
            <ul className="mt-4 flex flex-wrap gap-x-5 gap-y-1.5 text-forge-1 font-medium text-forge-text">
              {stage.points.map((point) => <li key={point} className="flex items-center gap-2"><span aria-hidden="true" className="h-1.5 w-1.5 rotate-45 bg-forge-gold" />{t(point)}</li>)}
            </ul>
          </div>
        </div>
        {children}
      </div>
      {stage.preview && stage.crop && <Preview name={stage.preview} caption={t(stage.caption ?? "")} crop={stage.crop} className={`emerge mt-7 preview-${stage.id}`} />}
    </section>
  );
}

/** Which nodes are above the reading line, two thirds of the way down the window. */
function useReached(root: RefObject<HTMLElement>): number {
  const [reached, setReached] = useState(-1);
  useEffect(() => {
    const nodes = [...(root.current?.querySelectorAll<HTMLElement>("[data-node]") ?? [])];
    const passed = new Set<Element>();
    const observer = new IntersectionObserver((entries) => {
      for (const { target, isIntersecting } of entries) {
        if (isIntersecting) passed.add(target);
        else passed.delete(target);
        target.toggleAttribute("data-on", isIntersecting);
      }
      setReached(passed.size - 1);
    }, { rootMargin: "1000000px 0px -34% 0px" });
    nodes.forEach((node) => observer.observe(node));
    return () => observer.disconnect();
  }, [root]);
  return reached;
}

/** The founder journey: six stages and the three studios, strung on the path of light. Returns how
 * far the reader has come through `onReach`. */
export function Journey({ root, studioLink, onReach }: { root: RefObject<HTMLElement>; studioLink?: (studio: string) => string; onReach: (node: number) => void }) {
  const { t } = useLanguage();
  const reached = useReached(root);
  useEffect(() => onReach(reached), [reached, onReach]);
  // The studios have a node each but belong to the fourth stage; the emblem is the last node.
  const stage = reached <= 3 ? reached : reached <= 6 ? 3 : reached - 3;

  return (
    <>
      <div className="journey-grid">
        <header id="how-it-works" className="scroll-mt-16 pb-14 lg:col-start-1 lg:row-[1/2] lg:pb-10">
          <p className="forge-eyebrow flex items-center gap-4 text-forge-gold"><span aria-hidden="true" className="h-px w-10 bg-current" />{t("The founder journey")}</p>
          <h2 className="mt-5 font-forge-display text-[clamp(2.5rem,4.3vw,4.25rem)] italic leading-[1.08] tracking-[-0.01em] text-forge-text">
            {t("From an idea to a")} <span className="metal-title pr-2">{t("real venture.")}</span>
          </h2>
          <p className="mt-5 max-w-md text-pretty text-forge-3 leading-relaxed text-forge-text-secondary">{t("The right tools at every step, for any kind of venture. Start wherever you are: no stage has to come first.")}</p>
        </header>
        {STAGES.map((s, i) => <StageCell key={s.id} stage={s} index={i} />)}
        {STUDIOS.map((s) => (
          <section key={s.name} aria-labelledby={`studio-${s.name}`} className={cell(s.at, s.side)}>
            <span data-node aria-hidden="true" className="node node-small" />
            <Preview name={s.name} caption={t(s.caption)} crop={s.crop} className={`emerge studio-${s.name}`} />
            <div className="reveal mt-5">
              <h3 id={`studio-${s.name}`} className="font-forge-display text-forge-5 italic text-forge-text">{t(s.title)}</h3>
              <p className="mt-1.5 max-w-md text-forge-2 leading-relaxed text-forge-text-secondary">{t(s.text)}</p>
              {studioLink && <Link to={studioLink(s.name)} className="mt-2 inline-flex min-h-[44px] items-center gap-2 text-forge-2 font-semibold text-forge-gold">{t("Open the studio")} <Icon name="arrow" className="h-4 w-4" /></Link>}
            </div>
          </section>
        ))}
        {LATER.map((s, i) => <StageCell key={s.id} stage={s} index={i + 4} />)}
      </div>

      <nav aria-label={t("The founder journey")} className="rail" data-shown={(reached >= 0 && stage < RAIL.length) || undefined}>
        {RAIL.map((s, i) => (
          <a key={s.id} href={`#${s.id}`} aria-current={i === stage ? "step" : undefined} data-done={i <= stage || undefined}><span>{t(s.title)}</span></a>
        ))}
      </nav>
    </>
  );
}
