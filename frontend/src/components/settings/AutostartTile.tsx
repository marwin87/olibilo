"use client";

import { useEffect, useState } from "react";
import { Power } from "lucide-react";
import { useTranslations } from "next-intl";
import { apiFetch } from "@/lib/api";
import { useToast } from "@/context/toast-context";
import { Switch } from "@/components/ui/Switch";
import { Tile } from "./Tile";

interface Autostart {
  enabled: boolean;
}

export function AutostartTile({
  t,
  isCollapsed,
  onToggle,
}: {
  t: ReturnType<typeof useTranslations>;
  isCollapsed?: boolean;
  onToggle?: () => void;
}) {
  const tp = useTranslations("SettingsPage");
  const showToast = useToast();
  const [enabled, setEnabled] = useState(false);

  useEffect(() => {
    apiFetch<Autostart>("/desktop/autostart").then((r) => setEnabled(r.enabled), () => {});
  }, []);

  function change(v: boolean) {
    apiFetch<Autostart>("/desktop/autostart", {
      method: "PUT",
      body: JSON.stringify({ enabled: v }),
    }).then(
      (r) => {
        setEnabled(r.enabled);
        showToast(tp("settingsSaved"));
      },
      () => {},
    );
  }

  return (
    <Tile
      color="purple"
      icon={Power}
      title={tp("autostart.title")}
      description={tp("autostart.description")}
      t={t}
      isCollapsed={isCollapsed}
      onToggle={onToggle}
    >
      <Switch checked={enabled} label={tp("autostart.toggle")} onChange={change} />
    </Tile>
  );
}
