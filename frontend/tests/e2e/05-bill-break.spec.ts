/**
 * Flow 5: A bill with an end month shows as Ended, or Paused when payments return later
 * Risk: the user ends or pauses a bill but the list gives no sign of it (looks active), or
 *       shows "Paused" for a bill that never comes back — they cannot tell what will happen.
 * Real boundaries: auth, POST /bills, PATCH /bills/:id (end_period + resume_period), bills list.
 * Each test uses a fresh isolated user → exactly one bill on the list.
 */
import { test, expect } from '@playwright/test';
import { loginNewUser, createBillViaApi, endBillViaApi, monthOffset } from './helpers';

test('a bill with a break is marked Paused and says when it resumes', async ({ page }) => {
  const billName = `E2E Break ${Date.now()}`;
  await loginNewUser(page);
  const id = await createBillViaApi(page, billName, undefined, { startPeriod: monthOffset(-2) });
  await endBillViaApi(page, id, monthOffset(-1), monthOffset(3));

  await page.goto('/dashboard/bills');
  const tile = page.getByTestId('bill-tile');
  await expect(tile.getByText(billName, { exact: true })).toBeVisible();
  await expect(tile.getByText('Paused', { exact: true })).toBeVisible();
  await expect(tile.getByText(/Resumes:/)).toBeVisible();
});

test('a bill that ended for good is marked Ended and has no resume date', async ({ page }) => {
  const billName = `E2E Ended ${Date.now()}`;
  await loginNewUser(page);
  const id = await createBillViaApi(page, billName, undefined, { startPeriod: monthOffset(-2) });
  await endBillViaApi(page, id, monthOffset(-1));

  // Ended for good: hidden from the list until "Show ended" is pressed.
  await page.goto('/dashboard/bills');
  await expect(page.getByText(billName, { exact: true })).toHaveCount(0);
  await page.getByRole('button', { name: /Show ended/ }).first().click();
  const tile = page.getByTestId('bill-tile');
  await expect(tile.getByText('Ended', { exact: true })).toBeVisible();
  await expect(tile.getByText(/Last payment:/)).toBeVisible();
  await expect(tile.getByText(/Resumes:/)).toHaveCount(0);
});
