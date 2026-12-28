"use client";

import { useEffect } from "react";
import { IS_DESKTOP } from "@/lib/desktop";

export default function PwaRegister() {
  useEffect(() => {
    if (IS_DESKTOP) return; // the macOS app is not a PWA
    if ("serviceWorker" in navigator) {
      navigator.serviceWorker
        .register("/sw.js", { scope: "/", updateViaCache: "none" })
        .catch((err) => {
          if (process.env.NODE_ENV !== "production")
            console.warn("SW registration failed:", err);
        });
    }
  }, []);

  return null;
}
