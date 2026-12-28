"use client";

import { useEffect, useState } from "react";
import { Server } from "lucide-react";
import { useTranslations } from "next-intl";
import { ApiError, apiFetch } from "@/lib/api";
import { useToast } from "@/context/toast-context";
import { PasswordInput } from "@/components/ui/PasswordInput";
import { Switch } from "@/components/ui/Switch";
import { Tile } from "./Tile";

interface Smtp {
  host: string;
  port: number;
  user: string;
  use_tls: boolean;
  from_addr: string;
  has_password: boolean;
}

const INPUT =
  "w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-800 placeholder:text-slate-400 outline-none transition-all focus:border-green-500 focus:ring-2 focus:ring-green-100 dark:border-slate-600 dark:bg-slate-700 dark:text-slate-100 dark:focus:border-green-600 dark:focus:ring-green-900/40";
const LABEL = "block space-y-1 text-sm text-slate-600 dark:text-slate-300";

export function SmtpServerTile({
  t,
  onDirtyChange,
  isCollapsed,
  onToggle,
}: {
  t: ReturnType<typeof useTranslations>;
  onDirtyChange: (dirty: boolean) => void;
  isCollapsed?: boolean;
  onToggle?: () => void;
}) {
  const tp = useTranslations("SettingsPage");
  const showToast = useToast();
  const [saved, setSaved] = useState<Smtp | null>(null);
  const [form, setForm] = useState<Smtp | null>(null);
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<Smtp>("/auth/smtp").then(
      (s) => {
        setSaved(s);
        setForm(s);
      },
      () => setError(tp("smtp.loadFailed")),
    );
  }, [tp]);

  const dirty = password !== "" || JSON.stringify(form) !== JSON.stringify(saved);
  useEffect(() => onDirtyChange(dirty), [dirty, onDirtyChange]);

  async function save() {
    if (!form) return;
    setBusy(true);
    setError(null);
    try {
      const next = await apiFetch<Smtp>("/auth/smtp", {
        method: "PUT",
        body: JSON.stringify({ ...form, password: password || null }),
      });
      setSaved(next);
      setForm(next);
      setPassword("");
      showToast(tp("settingsSaved"));
    } catch (err) {
      const status = err instanceof ApiError ? err.status : 0;
      // 400: the stored password is not sent to a changed server; 422: not a mail port.
      setError(
        tp(status === 400 ? "smtp.passwordRequired" : status === 422 ? "smtp.badPort" : "smtp.saveFailed"),
      );
    } finally {
      setBusy(false);
    }
  }

  async function sendTest() {
    setBusy(true);
    setError(null);
    try {
      await apiFetch("/auth/smtp/test", { method: "POST" });
      showToast(tp("smtp.testSent"));
    } catch {
      setError(tp("smtp.testFailed"));
    } finally {
      setBusy(false);
    }
  }

  const field = (key: "host" | "port" | "user" | "from_addr", type = "text") =>
    form && (
      <label className={LABEL}>
        <span>{tp(`smtp.${key}`)}</span>
        <input
          className={INPUT}
          type={type}
          autoCapitalize="off"
          spellCheck={false}
          value={form[key]}
          onChange={(e) =>
            setForm({ ...form, [key]: key === "port" ? Number(e.target.value) : e.target.value })
          }
        />
      </label>
    );

  return (
    <Tile
      color="yellow"
      icon={Server}
      title={tp("smtp.title")}
      description={tp("smtp.description")}
      t={t}
      isCollapsed={isCollapsed}
      onToggle={onToggle}
      isDirty={dirty}
      isSaving={busy}
      saveError={error}
      onSave={save}
      onCancel={() => {
        setForm(saved);
        setPassword("");
        setError(null);
      }}
    >
      {field("host")}
      {field("port", "number")}
      {field("user")}
      <label className={LABEL}>
        <span>{tp("smtp.password")}</span>
        <PasswordInput
          className={INPUT}
          autoComplete="off"
          value={password}
          placeholder={form?.has_password ? tp("smtp.passwordSaved") : ""}
          onChange={(e) => setPassword(e.target.value)}
        />
      </label>
      {field("from_addr")}
      {form && (
        <Switch checked={form.use_tls} onChange={(v) => setForm({ ...form, use_tls: v })} label={tp("smtp.useTls")} />
      )}
      <button
        type="button"
        onClick={sendTest}
        disabled={busy || dirty || !saved?.host}
        className="rounded-lg border border-slate-200 bg-white px-4 py-1.5 text-sm font-medium text-slate-600 shadow-sm transition-all hover:border-slate-300 hover:bg-slate-50 disabled:opacity-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700"
      >
        {tp("smtp.sendTest")}
      </button>
    </Tile>
  );
}
