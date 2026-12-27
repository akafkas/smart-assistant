import { test, expect } from '@playwright/test';

test('a new chunk appears in every open panel, and is marked as embedded', async ({ page, context }) => {
  const otherPanel = await context.newPage();
  for (const panel of [page, otherPanel]) {
    const live = panel.waitForEvent('websocket');
    const loaded = panel.waitForResponse((response) => response.url().endsWith('/chunks'));
    await panel.goto('/');
    await Promise.all([live, loaded]);
  }

  const text = `E2E chunk ${crypto.randomUUID()}`;
  await page.getByPlaceholder('Enter new text').fill(text);
  await page.getByRole('button', { name: 'Add' }).click();

  for (const panel of [page, otherPanel]) {
    await panel.getByPlaceholder('Search all columns...').fill(text);
    await expect(panel.locator('tbody tr')).toHaveCount(1);
    await expect(panel.locator('tbody tr')).toContainText(text);
    await expect(panel.locator('tbody tr')).toContainText('✅');
  }

  await otherPanel.getByTitle('Delete').click();
  await expect(page.locator('tbody tr')).toHaveCount(0);
});
