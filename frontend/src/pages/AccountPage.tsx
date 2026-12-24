import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import * as api from "../services/api";
import { useAuth } from "../context/AuthContext";
import { LanguageSelector } from "../components/language/LanguageSelector";
import { ThemeToggle } from "../components/layout/ThemeToggle";
import { useLanguage } from "../context/LanguageContext";
import { Button } from "../primitives/Button";
import { GlassCard } from "../primitives/GlassCard";
import { TextField } from "../primitives/TextField";
import { ROLES, type Role } from "../types/auth";
import { ROLE_HINTS } from "./SignInPage";

function reason(err: unknown): string {
  if (err instanceof api.ApiError && typeof err.detail === "string") return err.detail;
  return "Something went wrong. Please try again.";
}

function PasswordInput(props: { label: string; value: string; onChange: (v: string) => void; autoComplete: string }) {
  const { t } = useLanguage();
  return (
    <div>
      <span aria-hidden="true" className="text-forge-1 text-forge-text-tertiary">
        {t(props.label)}
      </span>
      <div className="rounded-forge-md border border-forge-text/[.12] bg-forge-surface-1 px-4">
        <TextField label={t(props.label)} type="password" value={props.value} onChange={props.onChange} autoComplete={props.autoComplete} required />
      </div>
    </div>
  );
}

const SECTION = "metal-panel scroll-mt-24 rounded-forge-lg p-6";

export function AccountPage() {
  const { user, signOut, setRoles, forgetAccount } = useAuth();
  const navigate = useNavigate();
  const { t } = useLanguage();
  const [roles, setRoleSet] = useState<Role[]>(user?.roles ?? []);
  const [primary, setPrimary] = useState<Role>(user?.primary_role ?? "founder");
  const [rolesMsg, setRolesMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [pwMsg, setPwMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [deletePw, setDeletePw] = useState("");
  const [deleteMsg, setDeleteMsg] = useState<string | null>(null);

  if (!user) return null;
  const minor = user.age_group === "minor";

  function toggle(role: Role) {
    const has = roles.includes(role);
    const updated = has ? roles.filter((r) => r !== role) : [...roles, role];
    setRoleSet(updated);
    if (has && primary === role) setPrimary(updated[0] ?? "founder");
  }

  async function saveRoles(event: FormEvent) {
    event.preventDefault();
    try {
      await setRoles(primary, roles);
      setRolesMsg({ ok: true, text: t("Roles saved.") });
    } catch (err) {
      setRolesMsg({ ok: false, text: t(reason(err)) });
    }
  }

  async function savePassword(event: FormEvent) {
    event.preventDefault();
    try {
      await api.changePassword(current, next);
      setCurrent("");
      setNext("");
      setPwMsg({ ok: true, text: t("Password changed. Your other devices were signed out.") });
    } catch (err) {
      setPwMsg({ ok: false, text: t(reason(err)) });
    }
  }

  async function removeAccount(event: FormEvent) {
    event.preventDefault();
    try {
      await api.deleteAccount(deletePw);
      forgetAccount();
      navigate("/", { replace: true });
    } catch (err) {
      setDeleteMsg(t(reason(err)));
    }
  }

  const status = (m: { ok: boolean; text: string } | null) =>
    m && (
      <p role={m.ok ? "status" : "alert"} className={`text-forge-2 ${m.ok ? "text-forge-text-secondary" : "text-forge-risk"}`}>
        {m.text}
      </p>
    );

  return (
    <main className="min-h-[100dvh] w-full px-4 pb-24 pt-20 font-forge-sans sm:px-6 md:pt-8">
      <div className="mx-auto grid max-w-[88rem] grid-cols-[minmax(0,1fr)] items-start gap-x-10 gap-y-8 lg:grid-cols-[13rem_minmax(0,1fr)]">
        <header className="flex min-w-0 items-center gap-4 lg:col-span-2">
          <span aria-hidden="true" className="flex h-14 w-14 shrink-0 items-center justify-center rounded-full metal-gold text-forge-4 font-semibold">
            {user.display_name.trim().charAt(0).toUpperCase()}
          </span>
          <div className="min-w-0">
            <p className="text-forge-1 font-semibold text-forge-accent">{t("Account")}</p>
            <h1 className="mt-1 truncate font-semibold tracking-tight text-forge-6 text-forge-text">{user.display_name}</h1>
            <p className="truncate text-forge-2 text-forge-text-tertiary">{user.email}</p>
          </div>
        </header>

        <nav aria-label={t("Account sections")} className="flex flex-wrap gap-x-4 gap-y-2 whitespace-nowrap text-forge-2 lg:sticky lg:top-6 lg:flex-col lg:gap-2">
          {[["roles", "Your roles"], ["appearance", "Appearance and language"], ["password", "Change password"], ["session", "Session"], ["delete", "Delete account"]].map(([id, label]) => (
            <a key={id} href={`#account-${id}`} className="text-forge-text-secondary underline-offset-4 hover:text-forge-text hover:underline">{t(label)}</a>
          ))}
        </nav>
        <div className="min-w-0 gap-6 xl:columns-2 [&>*]:mb-6 [&>*]:break-inside-avoid">
        <section id="account-roles" className={SECTION}>
          <form onSubmit={saveRoles} className="space-y-4">
            <h2 className="font-semibold tracking-tight text-forge-4 text-forge-text">{t("Your roles")}</h2>
            <fieldset className="space-y-2">
              <legend className="sr-only">{t("Your roles")}</legend>
              {ROLES.map((role) => {
                const blocked = minor && (role === "investor" || role === "supplier");
                return (
                  <div key={role} className={`flex items-start gap-3 text-forge-2 ${blocked ? "opacity-50" : ""}`}>
                    <input
                      id={`role-${role}`}
                      type="checkbox"
                      className="mt-1"
                      checked={roles.includes(role)}
                      disabled={blocked}
                      onChange={() => toggle(role)}
                    />
                    <label htmlFor={`role-${role}`}>
                      <span className="font-medium text-forge-text">{t(role.charAt(0).toUpperCase() + role.slice(1))}</span>
                      <span className="block text-forge-1 text-forge-text-tertiary">
                        {blocked ? t("Available to adults only") : t(ROLE_HINTS[role])}
                      </span>
                    </label>
                  </div>
                );
              })}
            </fieldset>
            <label className="block text-forge-2 text-forge-text-secondary">
              {t("Main role")}
              <select
                value={primary}
                onChange={(e) => setPrimary(e.target.value as Role)}
                className="ml-3 rounded-forge-md border border-forge-text/[.12] bg-forge-surface-1 px-3 py-2"
              >
                {roles.map((role) => (
                  <option key={role} value={role}>
                    {t(role.charAt(0).toUpperCase() + role.slice(1))}
                  </option>
                ))}
              </select>
            </label>
            <Button type="submit" variant="secondary" disabled={roles.length === 0}>
              {t("Save roles")}
            </Button>
            {status(rolesMsg)}
          </form>
        </section>

        <section id="account-appearance" className={SECTION}>
          <h2 className="text-forge-4 font-semibold tracking-tight">{t("Appearance and language")}</h2>
          <div className="mt-4 flex flex-wrap items-center gap-3">
            <ThemeToggle />
            <LanguageSelector />
          </div>
        </section>

        <section id="account-password" className={SECTION}>
          <form onSubmit={savePassword} className="space-y-4">
            <h2 className="font-semibold tracking-tight text-forge-4 text-forge-text">{t("Change password")}</h2>
            <PasswordInput label="Current password" value={current} onChange={setCurrent} autoComplete="current-password" />
            <PasswordInput label="New password" value={next} onChange={setNext} autoComplete="new-password" />
            <Button type="submit" variant="secondary">
              {t("Change password")}
            </Button>
            {status(pwMsg)}
          </form>
        </section>

        <section id="account-session" className={SECTION}>
          <h2 className="font-semibold tracking-tight text-forge-4 text-forge-text">{t("Session")}</h2>
          <Button
            className="mt-4"
            variant="secondary"
            onClick={async () => {
              await signOut();
              navigate("/", { replace: true });
            }}
          >
            {t("Sign out")}
          </Button>
        </section>

        <GlassCard id="account-delete" className="scroll-mt-24 p-6">
          <form onSubmit={removeAccount} className="space-y-4">
            <h2 className="font-semibold tracking-tight text-forge-4 text-forge-text">{t("Delete account")}</h2>
            <p className="text-forge-2 text-forge-text-secondary">
              {t("This permanently deletes your account and every venture you own, including its analyses. It cannot be undone.")}
            </p>
            <PasswordInput label="Confirm with your password" value={deletePw} onChange={setDeletePw} autoComplete="current-password" />
            <Button type="submit" variant="ghost" className="text-forge-risk hover:text-forge-risk">
              {t("Delete my account")}
            </Button>
            {deleteMsg && (
              <p role="alert" className="text-forge-2 text-forge-risk">
                {deleteMsg}
              </p>
            )}
          </form>
        </GlassCard>
        </div>
      </div>
    </main>
  );
}
