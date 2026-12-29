import { useRef, useState, type PointerEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useCurrentVenture } from "../app/currentVenture";
import { Emblem } from "../components/brand/Emblem";
import { HeroMedia } from "../components/brand/HeroMedia";
import { Wordmark } from "../components/brand/Wordmark";
import { Cosmos, Painted } from "../components/landing/Cosmos";
import { Journey } from "../components/landing/Journey";
import { LightPath } from "../components/landing/LightPath";
import { RIDGE } from "../components/landing/shaders";
import { LanguageSelector } from "../components/language/LanguageSelector";
import { AboutModelModal } from "../components/layout/AboutModelModal";
import { ThemeToggle } from "../components/layout/ThemeToggle";
import { useOptionalAuth } from "../context/AuthContext";
import { useLanguage } from "../context/LanguageContext";
import { Icon } from "../primitives/Icon";
import { HOSTED } from "../services/api";

const NAV = "nav-link flex min-h-[44px] items-center px-1 text-forge-1 sm:text-forge-2 text-forge-text-secondary transition-colors hover:text-forge-text";
const GOLD = "metal-gold lit magnetic flex min-h-[56px] items-center gap-3 rounded-full px-8 text-forge-3 font-semibold";
const FEATURES = [
  ["spark", "Plan from a sentence", "#imagine"],
  ["location", "Study the market", "#discover"],
  ["design", "Design in 3D", "#studios"],
  ["finance", "Model the finances", "#validate"],
  ["execution", "Launch step by step", "#launch"],
] as const;

/** Tells the metal under the pointer where the light falls (`--mx`, `--my`, 0 to 1). */
function followLight(event: PointerEvent) {
  const metal = (event.target as Element).closest<HTMLElement>("[data-lit]");
  if (!metal || event.pointerType === "touch") return;
  const box = metal.getBoundingClientRect();
  metal.style.setProperty("--mx", String((event.clientX - box.left) / box.width));
  metal.style.setProperty("--my", String((event.clientY - box.top) / box.height));
}

/** The landing page: a hero, the founder journey strung on a path of light, and the emblem the path
 * leads to. The scenery is drawn by the page; every screen shown is the application itself. */
export function ThresholdPage() {
  const navigate = useNavigate();
  const { t, language } = useLanguage();
  const signedIn = useOptionalAuth()?.status === "authenticated";
  const venture = useCurrentVenture();
  const [aboutOpen, setAboutOpen] = useState(false);
  const [paused, setPaused] = useState(false);
  const [reached, setReached] = useState(-1);
  const journey = useRef<HTMLDivElement>(null);

  return (
    <main lang={language} onPointerMove={followLight} data-paused={paused || undefined} className="landing relative font-forge-sans">
      <Cosmos />
      <section className="relative mx-auto flex min-h-[min(100dvh,68rem)] max-w-[104rem] flex-col px-5 sm:px-10 lg:px-8 xl:px-16">
        <nav aria-label={t("Primary")} className="relative z-10 flex flex-wrap items-center gap-x-4 gap-y-2 xl:gap-x-8 py-4 sm:py-6">
          <Wordmark large className="logo-reveal mr-auto" />
          <div className="order-last flex w-full flex-wrap items-center justify-between gap-x-4 lg:flex-nowrap lg:order-none lg:w-auto xl:gap-8">
            <a href="#how-it-works" className={NAV}>{t("How it works")}</a>
            <a href="#studios" className={NAV}>{t("Design studios")}</a>
            <Link to="/history" className={NAV}>{t("History")}</Link>
            <button type="button" onClick={() => setAboutOpen(true)} className={NAV}>{t("About")}</button>
          </div>
          <div className="flex flex-wrap items-center gap-1.5 sm:gap-2">
            <ThemeToggle />
            <LanguageSelector />
            <Link to={signedIn ? "/home" : "/sign-in"} data-lit className="metal-gold lit flex min-h-[44px] items-center whitespace-nowrap rounded-full px-4 text-forge-2 font-semibold sm:px-5">
              {t(signedIn ? "Open my home" : "Sign in")}
            </Link>
          </div>
        </nav>

        <div className="relative flex flex-1 flex-col justify-center py-6 lg:py-10">
          <div className="hero-words relative z-10 lg:w-[52%]">
            <p className="forge-eyebrow flex items-center gap-4 text-forge-gold">{t("Your venture building studio")}<span aria-hidden="true" className="h-px w-12 bg-current" /></p>
            <h1 className="mt-5 font-forge-display text-[clamp(2.9rem,6.1vw,6.4rem)] leading-[1.02] tracking-[-0.02em] text-forge-text">
              <span className="word-rise">{t("Turn ideas into")}</span>{" "}
              <span className="word-rise"><em className="metal-title sweep pr-3">{t("real ventures")}</em></span>
            </h1>
            <p className="mt-6 max-w-[33rem] lg:max-xl:max-w-[25rem] text-pretty text-forge-3 leading-relaxed text-forge-text-secondary">
              {t("Any industry, one place: understand the market, design in 3D, plan the finances and launch a business, a product or an app.")}
            </p>
            <div className="mt-9 flex flex-wrap items-center gap-4">
              <button type="button" data-lit onClick={() => navigate("/new/idea")} className={GOLD}>{t("Create your venture")} <Icon name="arrow" /></button>
              <a href="#how-it-works" data-lit className="metal-silver lit magnetic flex min-h-[56px] items-center rounded-full px-8 text-forge-3 font-medium">{t("See how it works")}</a>
            </div>
          </div>
          <HeroMedia paused={paused} onPause={setPaused} className="-mx-5 mt-8 sm:mx-0 lg:absolute lg:-right-8 lg:top-1/2 lg:mt-0 lg:w-[61.5%] lg:-translate-y-1/2 xl:-right-14" />
        </div>

        <ul aria-label={t("What you can do")} className="stagger relative z-10 grid grid-cols-2 gap-3 pb-8 sm:grid-cols-3 lg:grid-cols-5 lg:gap-5">
          {FEATURES.map(([icon, label, to]) => (
            <li key={label} className="last:max-sm:col-span-2">
              <a href={to} data-lit className="feature-tile lit flex h-full min-h-[108px] flex-col items-center justify-center gap-3 px-3 text-center text-forge-2 font-medium text-forge-text">
                <Icon name={icon} className="h-8 w-8 text-forge-gold" />{t(label)}
              </a>
            </li>
          ))}
        </ul>
      </section>

      <div ref={journey} className="journey relative isolate">
        <LightPath root={journey} active={reached} still={paused} />
        <div className="mx-auto max-w-[104rem] px-5 pt-24 sm:px-10 lg:px-8 lg:pt-32 xl:px-16">
          <Journey root={journey} onReach={setReached} studioLink={venture && signedIn ? (studio) => `/ventures/${venture.id}/plan?tab=design&studio=${studio}` : undefined} />
        </div>

        <section aria-labelledby="forge-first" className="finale relative isolate mt-10 overflow-hidden">
          <Painted fragment={RIDGE} className="ridge absolute inset-0 -z-10 h-full w-full" />
          <div className="mx-auto grid max-w-[104rem] items-center gap-10 px-5 pb-16 pt-40 sm:px-10 lg:grid-cols-[minmax(0,0.8fr)_minmax(0,1.2fr)] lg:px-16 lg:pb-28 lg:pt-72">
            <div className="emblem-seat relative mx-auto">
              <span data-node aria-hidden="true" className="absolute left-1/2 top-[6%] h-0 w-0" />
              <Emblem large className="h-60 w-60 sm:h-80 sm:w-80" />
            </div>
            <div className="reveal finale-words lg:border-l lg:pl-14">
              <h2 id="forge-first" className="text-balance font-forge-display text-[clamp(2.5rem,4.3vw,4.5rem)] italic leading-[1.06] tracking-[-0.01em] text-forge-text">{t("What will you forge first?")}</h2>
              <p className="mt-5 max-w-xl text-forge-3 leading-relaxed text-forge-text">{t("Everything you decide comes together in your Venture Blueprint: the idea, its evidence, the design, the money and the next step, ready to print or present.")}</p>
              <p className="mt-3 max-w-xl text-forge-2 leading-relaxed text-forge-text-secondary">{t(HOSTED ? "Answered by an open AI model on a free daily allowance. The assistant asks before it changes anything." : "Runs on your own computer with a local AI model. The assistant asks before it changes anything.")}</p>
              <button type="button" data-lit onClick={() => navigate("/new/idea")} className={`${GOLD} mt-8`}>{t("Start with a sentence")} <Icon name="arrow" /></button>
            </div>
          </div>
        </section>
      </div>
      <AboutModelModal open={aboutOpen} onClose={() => setAboutOpen(false)} />
    </main>
  );
}
