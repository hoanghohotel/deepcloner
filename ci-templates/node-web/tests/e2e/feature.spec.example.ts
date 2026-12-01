// Example only, for an approved Project CRUD feature. Do not rename until
// selectors, test account, isolated seeded database and locales are configured.
// Must be adapted to actual observed/approved business requirements.
import { test, expect } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { randomUUID } from 'node:crypto';

test('approved create project flow persists after reload', async ({page}) => {
  const name = `CI-${randomUUID()}`;
  await page.goto('/projects');
  await page.getByTestId('create-project').click();
  await expect(page.getByRole('dialog')).toBeVisible();
  await page.getByTestId('project-name').fill(name);
  await page.getByTestId('project-submit').click();
  await expect(page.getByText(name,{exact:true})).toBeVisible();
  await page.reload();
  await expect(page.getByText(name,{exact:true})).toBeVisible();
});

test('approved project screen accessibility', async ({page}) => {
  await page.goto('/projects');
  await expect(page.getByTestId('projects-screen')).toBeVisible();
  const result = await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa','wcag21a','wcag21aa']).analyze();
  expect(result.violations.filter(v => ['critical','serious'].includes(v.impact ?? ''))).toEqual([]);
});
