import { expect, test, type Page } from '@playwright/test';
import { randomUUID } from 'node:crypto';

const password = 'local browser test password';
const image = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAFAAAAAwCAIAAAAJh2qgAAAAVklEQVR4nO3PAQ3AIADAMMALLlCI6rv4k71VsM197viT9XXA2wzXGa4zXGe4znCd4TrDdYbrDNcZrjNcZ7jOcJ3hOsN1husM1xmuM1xnuM5wneE6w3UPIfMBS5jKdrMAAAAASUVORK5CYII=', 'base64');

async function register(page: Page) {
  const email = `browser-${randomUUID().slice(0, 8)}@example.com`;
  await page.goto('/');
  await page.getByRole('button', { name: 'Create an account' }).click();
  await page.getByLabel('Name', { exact: true }).fill('Studio Owner');
  await page.getByLabel('Email', { exact: true }).fill(email);
  await page.getByLabel('Password', { exact: true }).fill(password);
  await page.getByRole('button', { name: 'Create account' }).click();
  await expect(page.getByRole('button', { name: 'Sign out' })).toBeVisible();
  return email;
}

async function createProject(page: Page, title: string) {
  await page.getByPlaceholder('New project name').fill(title);
  await page.getByRole('button', { name: 'Create project' }).click();
  await expect(page.getByRole('button', { name: 'Save project brief' })).toBeVisible();
}

test('account, design generation, private asset, dashboard and logout', async ({ page, browser }) => {
  const email = await register(page);
  await createProject(page, 'Launch campaign');
  const prompt = page.getByPlaceholder('E.g., Create a poster for an AI hackathon...');
  await prompt.fill('A minimalist blue LinkedIn banner for a launch.');
  const jobResponse = page.waitForResponse((response) =>
    response.url().includes('/api/v1/chat') && response.request().method() === 'POST');
  await prompt.press('Enter');
  const submitted = await jobResponse;
  expect([200, 202]).toContain(submitted.status());
  let asset: string;
  if (submitted.status() === 202) {
    const result = await submitted.json();
    await page.getByText('Job history', { exact: true }).click();
    await expect(page.getByText(/Pending|Queued|Processing|Completed/).first()).toBeVisible();
    await expect.poll(async () => (await page.request.get(`/api/v1/jobs/${result.job.id}`)).json()
      .then((status) => status.state)).toBe('COMPLETED');
    asset = (await (await page.request.get(`/api/v1/jobs/${result.job.id}/result`)).json()).generated_image_url;
    await page.reload();
    await page.getByText('Job history', { exact: true }).click();
    await expect(page.getByText('Completed', { exact: true })).toBeVisible();
  } else {
    asset = (await submitted.json()).generated_image_url;
  }
  expect(asset).toMatch(/^[a-f0-9]{32}$/);
  const assetUrl = `/api/v1/assets/${asset}`;
  expect((await page.request.get(assetUrl)).status()).toBe(200);
  const anonymous = await browser.newContext();
  try {
    expect((await anonymous.request.get(assetUrl)).status()).toBe(401);
  } finally {
    await anonymous.close();
  }
  await page.getByRole('link', { name: 'Dashboard' }).click();
  await expect(page.getByRole('link', { name: 'Launch campaign' })).toBeVisible();
  await expect(page.getByRole('img', { name: 'Saved design' }).first()).toBeVisible();
  await page.getByRole('button', { name: 'Sign out' }).click();
  await expect(page.getByRole('heading', { name: 'Sign in to CoD AI' })).toBeVisible();
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill(password);
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Sign out' })).toBeVisible();
});

test('guest feedback, approved revision, version comparison and editor persistence', async ({ page, browser }) => {
  await register(page);
  await createProject(page, 'Brand review');
  const upload = page.request.post.bind(page.request);
  const project = (await (await page.request.get('/api/v1/projects')).json()).items[0].id as string;
  const response = await upload(`/api/v1/projects/${project}/versions`, {
    headers: { 'X-CoD-Request': '1' },
    multipart: { file: { name: 'example.png', mimeType: 'image/png', buffer: image }, label: 'First draft' },
  });
  expect(response.status()).toBe(200);
  await page.reload();
  await page.getByRole('button', { name: 'Create private review link' }).click();
  const share = await page.locator('p.break-all').textContent();
  expect(share).toContain('/review/');
  const guest = await browser.newContext();
  try {
    const review = await guest.newPage();
    await review.goto(share!);
    await expect(review.getByRole('img', { name: 'Design shared for review' })).toBeVisible();
    await review.locator('textarea').fill('Make the title easier to read.');
    await review.getByRole('button', { name: 'Submit feedback' }).click();
    await expect(review.getByText(/Thank you|submitted/i).first()).toBeVisible();
  } finally { await guest.close(); }
  await page.getByRole('button', { name: 'Build / refresh change list' }).click();
  const instruction = page.getByRole('button', { name: 'Accept instruction' }).first();
  await instruction.click();
  await page.getByRole('button', { name: 'Generate approved revision' }).click();
  await expect(page.getByRole('link', { name: 'Preview generated revision' })).toBeVisible();
  await page.getByRole('button', { name: 'Save as a new version' }).click();
  await expect(page.getByText('Compare with current', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Restore v1' }).click();
  await expect(page.getByText(/v1: First draft · Current/)).toBeVisible();
  await page.getByRole('link', { name: 'Dashboard' }).click();
  await page.getByRole('link', { name: 'Edit design' }).click();
  await page.getByRole('button', { name: 'Add text' }).click();
  await page.getByLabel('Layer text').fill('Opening Night');
  await page.getByRole('button', { name: 'Save design' }).click();
  await expect(page.getByText('Design saved.')).toBeVisible();
  await page.reload();
  await expect(page.getByRole('button', { name: /Opening Night/ })).toBeVisible();
});
