import { useState, type FormEvent } from "react";
import { Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { ApiError } from "../services/api";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../context/LanguageContext";
import { Button } from "../primitives/Button";
import { LightTrails } from "../components/brand/LightTrails";
import { mediaUrl } from "../components/brand/media";
import { Emblem } from "../components/brand/Emblem";
import { useIsDark } from "../theme/ThemeProvider";
import { GlassCard } from "../primitives/GlassCard";
import { TextField } from "../primitives/TextField";
import { ROLES, type AgeGroup, type Role } from "../types/auth";

type Mode = "signin" | "signup" | "recover";

export const ROLE_HINTS: Record<Role, string> = {
  founder: "Starting or planning a venture",
  collaborator: "Joining a venture as a cofounder or teammate",
  researcher: "Turning research into something people can use",
  mentor: "Reviewing ventures and giving feedback",
  investor: "Reviewing ventures shared with you",
  supplier: "Offering products or services to ventures",
};
const ADULT_ONLY: Role[] = ["investor", "supplier"];

/** Only same-site paths are honoured, so a crafted link cannot send someone elsewhere. */
export function safeNext(raw: string | null): string {
  if (!raw || !raw.startsWith("/") || raw.startsWith("//")) return "/home";
  // Browsers read "/\\host" like "//host", so backslashes and control characters are refused too.
  const unsafe = [...raw].some((ch) => ch === "\\" || ch.charCodeAt(0) < 0x20);
  return unsafe ? "/home" : raw;
}

function message(err: unknown): string {
  if (err instanceof ApiError) {
    if (Array.isArray(err.detail)) return "Check the highlighted details and try again.";
    return typeof err.detail === "string" ? err.detail : err.message;
  }
  return "Something went wrong. Please try again.";
}

function Field(props: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  type?: string;
  autoComplete?: string;
  hint?: string;
}) {
  const { t } = useLanguage();
  return (
    <div>
      <span aria-hidden="true" className="text-forge-1 text-forge-text-tertiary">
        {t(props.label)}
      </span>
      <div className="mt-1 rounded-forge-md border border-forge-text/20 bg-forge-surface-1 px-4 focus-within:border-forge-accent-2">
        <TextField
          label={t(props.label)}
          value={props.value}
          onChange={props.onChange}
          type={props.type ?? "text"}
          autoComplete={props.autoComplete}
          required
        />
      </div>
      {props.hint && <p className="mt-1 text-forge-1 text-forge-text-tertiary">{t(props.hint)}</p>}
    </div>
  );
}

function RecoveryCodePanel({ code, onDone }: { code: string; onDone: () => void }) {
  const [saved, setSaved] = useState(false);
  const { t } = useLanguage();
  return (
    <GlassCard className="mx-auto w-full max-w-lg p-8">
      <h1 className="font-semibold tracking-tight text-forge-5 text-forge-text">{t("Save your recovery code")}</h1>
      <p className="mt-3 text-forge-2 text-forge-text-secondary">
        {t(
          "There is no email reset. If you forget your password, this code is the only way back into your account. It is shown once and cannot be retrieved later. Store it somewhere private.",
        )}
      </p>
      <p
        aria-label={t("Recovery code")}
        className="mt-5 select-all rounded-forge-md border border-forge-text/[.16] bg-forge-surface-1 px-4 py-3 text-center font-mono text-forge-3 tracking-widest text-forge-text"
      >
        {code}
      </p>
      <label className="mt-5 flex items-start gap-3 text-forge-2 text-forge-text-secondary">
        <input
          type="checkbox"
          checked={saved}
          onChange={(e) => setSaved(e.target.checked)}
          className="mt-1 h-4 w-4"
        />
        {t("I have saved this recovery code")}
      </label>
      <Button className="mt-6 w-full" disabled={!saved} onClick={onDone}>
        {t("Continue")}
      </Button>
    </GlassCard>
  );
}

export function SignInPage() {
  const dark = useIsDark();
  const { status, signIn, signUp, recover, pendingRecoveryCode, acknowledgeRecoveryCode, error: sessionError } =
    useAuth();
  const navigate = useNavigate();
  const { t } = useLanguage();
  const [params] = useSearchParams();
  const next = safeNext(params.get("next"));

  const [mode, setMode] = useState<Mode>("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [role, setRole] = useState<Role>("founder");
  const [ageGroup, setAgeGroup] = useState<AgeGroup>("adult");
  const [recoveryCode, setRecoveryCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (status === "authenticated") {
    if (pendingRecoveryCode) {
      return (
        <main className="flex min-h-[100dvh] items-center justify-center px-6 py-14 font-forge-sans">
          <RecoveryCodePanel
            code={pendingRecoveryCode}
            onDone={() => {
              acknowledgeRecoveryCode();
              navigate(next, { replace: true });
            }}
          />
        </main>
      );
    }
    return <Navigate to={next} replace />;
  }

  function switchMode(value: Mode) {
    setMode(value);
    setError(null);
    setPassword("");
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (mode === "signin") await signIn(email.trim(), password);
      else if (mode === "signup")
        await signUp({ email: email.trim(), password, display_name: displayName.trim(), role, age_group: ageGroup });
      else await recover(email.trim(), recoveryCode.trim(), password);
    } catch (err) {
      setError(t(message(err)));
      setBusy(false);
    }
  }

  const picture = mediaUrl("sign-in", dark);
  const titles: Record<Mode, string> = {
    signin: "Welcome back",
    signup: "Create your account",
    recover: "Recover your account",
  };

  return (
    <main className="grid min-h-[100dvh] gap-6 px-4 pb-6 pt-20 font-forge-sans sm:px-6 lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)]">
      <section aria-label="VentureForge" className="metal-panel relative isolate hidden flex-col justify-end overflow-hidden rounded-[28px] p-12 lg:flex">
        {picture ? <img src={picture} alt="" className="absolute inset-0 -z-10 h-full w-full object-cover" /> : <LightTrails variant="hero" className="absolute inset-0 -z-10" />}
        {!picture && <Emblem large className="mx-auto mb-auto h-[min(26rem,48vh)] w-[min(26rem,48vh)]" />}
        <p className="text-balance text-[clamp(2.25rem,3.6vw,3.75rem)] font-bold leading-[1.04] tracking-tight text-forge-text">{t("Turn an idea into a plan you can defend.")}</p>
        <ul className="mt-6 grid gap-x-8 gap-y-3 text-forge-3 text-forge-text-secondary xl:grid-cols-2">
          {["Strategy and market evidence", "Finance you can check", "Designs you can edit", "People and suppliers who can help"].map((x) => (
            <li key={x} className="flex gap-3"><span aria-hidden="true" className="mt-2.5 h-2 w-2 shrink-0 rounded-full" style={{ background: "var(--metal-gold)" }} />{t(x)}</li>
          ))}
        </ul>
      </section>
      <GlassCard className="w-full max-w-xl self-center justify-self-center p-6 sm:p-10">
        <Emblem large className="mb-4 h-36 w-36 lg:hidden" />
        <h1 className="text-forge-6 font-bold tracking-tight text-forge-text">{t(titles[mode])}</h1>
        {mode === "signin" && (
          <p className="mt-2 text-forge-2 text-forge-text-secondary">
            {t("Your ventures, decisions and plans are saved to your account.")}
          </p>
        )}
        {sessionError && (
          <p role="status" className="mt-3 text-forge-2 text-forge-risk">
            {t(sessionError)}
          </p>
        )}

        <form onSubmit={submit} className="mt-6 space-y-5" noValidate={false}>
          {mode === "signup" && (
            <Field label="Your name" value={displayName} onChange={setDisplayName} autoComplete="name" />
          )}
          <Field label="Email" value={email} onChange={setEmail} type="email" autoComplete="email" />
          {mode === "recover" && (
            <Field label="Recovery code" value={recoveryCode} onChange={setRecoveryCode} autoComplete="off" />
          )}
          <Field
            label={mode === "recover" ? "New password" : "Password"}
            value={password}
            onChange={setPassword}
            type="password"
            autoComplete={mode === "signin" ? "current-password" : "new-password"}
            hint={mode === "signin" ? undefined : "At least 10 characters. Avoid common passwords."}
          />

          {mode === "signup" && (
            <>
              <fieldset>
                <legend className="text-forge-1 text-forge-text-tertiary">{t("Age")}</legend>
                <div className="mt-2 flex flex-wrap gap-4 text-forge-2 text-forge-text-secondary">
                  {(
                    [
                      ["adult", "I am 18 or older"],
                      ["minor", "I am under 18"],
                    ] as const
                  ).map(([value, label]) => (
                    <label key={value} className="flex items-center gap-2">
                      <input
                        type="radio"
                        name="age_group"
                        checked={ageGroup === value}
                        onChange={() => {
                          setAgeGroup(value);
                          if (value === "minor" && ADULT_ONLY.includes(role)) setRole("founder");
                        }}
                      />
                      {t(label)}
                    </label>
                  ))}
                </div>
              </fieldset>
              <fieldset>
                <legend className="text-forge-1 text-forge-text-tertiary">{t("How will you mainly use VentureForge?")}</legend>
                <div className="mt-2 grid gap-2 sm:grid-cols-2">
                  {ROLES.map((value) => {
                    const blocked = ageGroup === "minor" && ADULT_ONLY.includes(value);
                    return (
                      <div
                        key={value}
                        className={`flex items-start gap-3 rounded-forge-md border px-3 py-2 text-forge-2 transition-colors ${
                          role === value ? "border-forge-accent bg-forge-accent/10" : "border-forge-text/[.12]"
                        } ${blocked ? "opacity-50" : "text-forge-text-secondary"}`}
                      >
                        <input
                          id={`signup-role-${value}`}
                          type="radio"
                          name="role"
                          className="mt-1"
                          checked={role === value}
                          disabled={blocked}
                          onChange={() => setRole(value)}
                        />
                        <label htmlFor={`signup-role-${value}`}>
                          <span className="font-medium text-forge-text">{t(value.charAt(0).toUpperCase() + value.slice(1))}</span>
                          <span className="block text-forge-1 text-forge-text-tertiary">
                            {blocked ? t("Available to adults only") : t(ROLE_HINTS[value])}
                          </span>
                        </label>
                      </div>
                    );
                  })}
                </div>
                <p className="mt-2 text-forge-1 text-forge-text-tertiary">{t("You can add more roles later in your account.")}</p>
              </fieldset>
            </>
          )}

          {error && (
            <p role="alert" className="text-forge-2 text-forge-risk">
              {error}
            </p>
          )}

          <Button type="submit" className="w-full" disabled={busy}>
            {t(busy ? "Please wait…" : mode === "signin" ? "Sign in" : mode === "signup" ? "Create account" : "Reset password")}
          </Button>
        </form>

        <div className="mt-6 flex flex-wrap gap-x-6 gap-y-2 text-forge-2">
          {mode !== "signin" && (
            <button type="button" className="font-medium text-forge-accent underline-offset-4 hover:underline" onClick={() => switchMode("signin")}>
              {t("I already have an account")}
            </button>
          )}
          {mode !== "signup" && (
            <button type="button" className="font-medium text-forge-accent underline-offset-4 hover:underline" onClick={() => switchMode("signup")}>
              {t("Create an account")}
            </button>
          )}
          {mode === "signin" && (
            <button type="button" className="font-medium text-forge-accent underline-offset-4 hover:underline" onClick={() => switchMode("recover")}>
              {t("Forgot password")}
            </button>
          )}
        </div>
      </GlassCard>
    </main>
  );
}
