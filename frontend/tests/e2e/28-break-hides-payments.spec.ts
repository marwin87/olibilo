/**
 * Flow 28: A break removes a bill's unpaid payments from Payments; they return after it
 * Risk: the user ends a subscription for a few months but its unpaid payment keeps showing
 *       under Payments, or the payments never come back when the break is over.
 * Real boundaries: auth, PATCH /bills/:id, GET /bills/payments, POST /bills/sync-instances,
 * the Payments page.
 */
import { test, expect } from '@playwright/test';
import {
  createBillViaApi,
  endBillViaApi,
  loginNewUser,
  monthOffset,
  payFirstPaymentViaApi,
  syncPaymentsViaApi,
} from './helpers';

test('a bill in a break disappears from Payments and comes back when its break ends', async ({ page }) => {
  const billName = `E2E Netflix ${Date.now()}`;
  const row = page.getByText(billName, { exact: true });

  await loginNewUser(page);
  const id = await createBillViaApi(page, billName, undefined, { startPeriod: monthOffset(-1) });
  await syncPaymentsViaApi(page);

  // The unpaid payment for this month is listed.
  await page.goto('/dashboard/payments');
  await expect(row).toBeVisible();

  // The bill ends last month (break until 3 months ahead): this month's payment is gone.
  await endBillViaApi(page, id, monthOffset(-1), monthOffset(3));
  const paymentsLoaded = page.waitForResponse(
    (r) => r.url().includes('/bills/payments') && r.request().method() === 'GET',
  );
  await page.goto('/dashboard/payments');
  await paymentsLoaded;
  await expect(page.getByRole('heading', { level: 2 }).first()).toBeVisible();
  await expect(row).toHaveCount(0);

  // The break now ends this month: the payment is generated again.
  await endBillViaApi(page, id, monthOffset(-1), monthOffset(0));
  await syncPaymentsViaApi(page);
  await page.goto('/dashboard/payments');
  await expect(row).toBeVisible();
});

test('a paid payment survives the bill ending and can still be reverted', async ({ page }) => {
  const billName = `E2E Frozen ${Date.now()}`;
  await loginNewUser(page);
  const id = await createBillViaApi(page, billName, undefined, { startPeriod: monthOffset(-1) });
  await syncPaymentsViaApi(page);
  await payFirstPaymentViaApi(page);
  await endBillViaApi(page, id, monthOffset(-1));

  // Paid history stays visible after the end.
  await page.goto('/dashboard/payments');
  await expect(page.getByText(billName, { exact: true })).toBeVisible();
  await expect(page.getByText(/Paid on/)).toBeVisible();

  await page.getByLabel('Revert payment').click();
  await page.getByRole('dialog').getByRole('button', { name: 'Revert payment', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Mark as Paid' })).toBeVisible();
});
