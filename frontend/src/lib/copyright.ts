// One notice for the footer and Settings → About. The year follows the clock:
// "© 2026" now, "© 2026–2027" next year. Holder and first year live in messages/brand.json,
// shared with the e-mail and export footers (backend services/notify.py).
import { BRAND } from "@/lib/brand";

export const COPYRIGHT_HOLDER = BRAND.holder;

export function copyright(): string {
  const { firstYear } = BRAND;
  const year = new Date().getFullYear();
  return `© ${year > firstYear ? `${firstYear}–${year}` : firstYear} ${COPYRIGHT_HOLDER}`;
}
