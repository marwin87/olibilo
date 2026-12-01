import { apiFetch } from "./api";
import type { Category } from "./categories-api";

export type BillFrequency = "monthly" | "annual" | "one_off";

export interface BillTemplateOut {
  id: number;
  name: string;
  category: Category;
  frequency: BillFrequency;
  interval: number;
  amount: string;
  currency: string;
  due_day: number | null;
  /** Several payment days per cycle; null = just due_day. */
  due_days: number[] | null;
  due_month: number | null;
  /** One-off bills: their payment dates, and which of them are already paid. */
  dates: string[];
  paid_dates: string[];
  start_period: string | null;
  end_period: string | null;
  /** First month payments return after an end_period break; null = no return. */
  resume_period: string | null;
  notes: string | null;
  /** draft: no payments exist until activateBill. */
  status: "draft" | "active";
  /** Draft, nothing paid, or ended for good: the only bills deleteBill accepts. */
  can_delete: boolean;
  /** Paid payments a delete takes with it (confirm with deleteHistory). */
  paid_count: number;
  created_at: string;
}

/** Between end_period and resume_period nothing is generated: "paused" if payments return, else "ended". */
export function billBreak(
  t: Pick<BillTemplateOut, "status" | "end_period" | "resume_period">,
  thisMonth = new Date().toISOString().slice(0, 7),
): "ended" | "paused" | null {
  if (t.status !== "active" || !t.end_period || thisMonth <= t.end_period) return null;
  if (!t.resume_period) return "ended";
  return thisMonth < t.resume_period ? "paused" : null;
}

export interface BillTemplateCreate {
  name: string;
  category_id: number;
  frequency: BillFrequency;
  interval?: number;
  amount: string;
  currency?: string;
  due_day?: number | null;
  due_days?: number[] | null;
  /** One-off only: every payment date (YYYY-MM-DD), any months. */
  dates?: string[] | null;
  due_month?: number | null;
  /** Recurring only: first month (YYYY-MM); wins over due_month. */
  start_period?: string | null;
  end_period?: string | null;
  resume_period?: string | null;
  notes?: string | null;
}

export type BillTemplateUpdate = Partial<BillTemplateCreate> & {
  recreate_deleted_future?: boolean;
};

export function fetchBills(): Promise<BillTemplateOut[]> {
  return apiFetch<BillTemplateOut[]>("/bills");
}

export function createBill(data: BillTemplateCreate): Promise<BillTemplateOut> {
  return apiFetch<BillTemplateOut>("/bills", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

export function updateBill(
  id: number,
  data: BillTemplateUpdate,
): Promise<BillTemplateOut> {
  return apiFetch<BillTemplateOut>(`/bills/${id}`, {
    method: "PATCH",
    body: JSON.stringify(data),
  });
}

export function activateBill(id: number): Promise<BillTemplateOut> {
  return apiFetch<BillTemplateOut>(`/bills/${id}/activate`, { method: "POST" });
}

export function deleteBill(id: number, deleteHistory = false): Promise<void> {
  const qs = deleteHistory ? "?delete_history=true" : "";
  return apiFetch<void>(`/bills/${id}${qs}`, { method: "DELETE" });
}

export function hasDeletedFuture(id: number): Promise<{ has_deleted_future: boolean }> {
  return apiFetch<{ has_deleted_future: boolean }>(`/bills/${id}/has-deleted-future`);
}
