"use client";

import { useState } from "react";
import { Bell, BellOff } from "lucide-react";
import { useTranslations } from "next-intl";
import { useNotifications } from "@/hooks/useNotifications";
import { IS_DESKTOP } from "@/lib/desktop";
import { updateMe } from "@/lib/user-api";
import type { UserProfile } from "@/lib/user-api";
import { Switch } from "@/components/ui/Switch";
import { Tile } from "./Tile";
import { useToast } from "@/context/toast-context";

export function BrowserNotificationsTile({
  profile,
  t,
  isCollapsed,
  onToggle,
}: {
  profile: UserProfile;
  t: ReturnType<typeof useTranslations>;
  isCollapsed?: boolean;
  onToggle?: () => void;
}) {
  const tp = useTranslations("SettingsPage");
  const showToast = useToast();
  const { permission, isEnabled, requestPermission, setEnabled } = useNotifications(
    profile.browser_notifications_enabled,
  );

  // Desktop notifications come from the app itself: no browser permission to ask for.
  const [desktopOn, setDesktopOn] = useState(profile.browser_notifications_enabled);

  function changeDesktop(v: boolean) {
    setDesktopOn(v);
    updateMe({ browser_notifications_enabled: v }).then(
      () => showToast(tp("settingsSaved")),
      () => setDesktopOn(!v),
    );
  }

  return (
    <Tile
      color="yellow"
      icon={Bell}
      title={tp(IS_DESKTOP ? "browserNotifications.desktopTitle" : "browserNotifications.title")}
      description={tp("browserNotifications.description")}
      t={t}
      isCollapsed={isCollapsed}
      onToggle={onToggle}
    >
      {IS_DESKTOP ? (
        <Switch checked={desktopOn} onChange={changeDesktop} label={tp("browserNotifications.desktopToggle")} />
      ) : permission === "denied" ? (
        <div className="flex items-start gap-2 rounded-lg bg-red-50 dark:bg-red-900/30 border border-red-200 dark:border-red-700 px-3 py-2">
          <BellOff size={15} className="text-red-600 dark:text-red-400 mt-0.5 shrink-0" />
          <p className="text-sm text-red-700 dark:text-red-300">
            {tp("browserNotifications.blockedWarning")}
          </p>
        </div>
      ) : permission === "granted" ? (
        <div className="flex flex-col gap-2">
          <Switch
            checked={isEnabled}
            onChange={(v) => setEnabled(v, () => showToast(tp("settingsSaved")))}
            label={tp("browserNotifications.toggle")}
          />
          <p className="text-xs text-slate-400 dark:text-slate-500">
            {tp("browserNotifications.osHint")}
          </p>
        </div>
      ) : (
        <button
          onClick={requestPermission}
          className="rounded-lg border border-green-700 bg-green-700 px-4 py-1.5 text-sm font-medium text-white shadow-sm transition-all hover:border-green-800 hover:bg-green-800"
        >
          {tp("browserNotifications.enable")}
        </button>
      )}
    </Tile>
  );
}
