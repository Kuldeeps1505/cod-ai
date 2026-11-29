import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page, type Route } from '@playwright/test';
import { randomUUID } from 'node:crypto';

const password = 'local browser test password';
const headers = { 'X-CoD-Request': '1' };
const image = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAFAAAAAwCAIAAAAJh2qgAAAAVklEQVR4nO3PAQ3AIADAMMALLlCI6rv4k71VsM197viT9XXA2wzXGa4zXGe4znCd4TrDdYbrDNcZrjNcZ7jOcJ3hOsN1husM1xmuM1xnuM5wneE6w3UPIfMBS5jKdrMAAAAASUVORK5CYII=', 'base64');

async function register(page: Page) {
  const email = `browser-${randomUUID().slice(0, 8)}@example.com`;
  await page.goto('/');
  await page.getByRole('button', { name: 'Create an account' }).click();
  await page.getByLabel('Name', { exact: true }).fill('Studio Owner');
  await page.getByLabel('Email', { exact: true }).fill(email);
  await page.getByLabel('Password', { exact: true }).fill(password);
  await page.getByRole('button', { name: 'Create account' }).click();
  await expect(page.getByRole('heading', { name: 'Workspace overview' })).toBeVisible();
  return email;
}

async function createProject(page: Page, title: string) {
  await page.getByRole('link', { name: 'New project' }).click();
  const modal = page.getByRole('dialog', { name: 'Create project' });
  await expect(modal.getByLabel('Project name')).toBeFocused();
  await modal.getByLabel('Project name').fill(title);
  await modal.getByRole('button', { name: 'Create project' }).click();
  await expect(page.getByRole('heading', { name: title, exact: true })).toBeVisible();
  return new URL(page.url()).pathname.split('/').at(-1)!;
}

async function fault(route: Route, status: number, code: string, message: string) {
  await route.fulfill({ status, json: { error: { code, message, retryable: true, request_id: 'browser-fixture' } } });
}

test('account, design generation, private media, download and editor history', async ({ page, browser, baseURL }) => {
  const email = await register(page);
  const project = await createProject(page, 'Launch campaign');
  await page.getByRole('button', { name: 'Edit brief' }).click();
  await page.getByLabel('Project description').fill('A launch for the new visual identity.');
  await page.getByRole('button', { name: 'Save project brief' }).click();
  await expect(page.getByText('Project updated.')).toBeVisible();
  await page.getByRole('link', { name: 'Open in Studio' }).click();
  const prompt = page.getByRole('textbox', { name: 'Design prompt' });
  await prompt.fill('A minimalist blue LinkedIn banner for a launch.');
  await page.getByRole('combobox', { name: 'Aspect ratio' }).selectOption('16:9');
  const submitted = page.waitForResponse((response) =>
    response.url().endsWith('/api/v1/chat') && response.request().method() === 'POST');
  await expect(page.getByRole('button', { name: 'Send', exact: true })).toBeEnabled();
  await prompt.press('Enter');
  const response = await submitted;
  expect(response.status()).toBe(200);
  const asset: string = (await response.json()).generated_image_url;
  expect(asset).toMatch(/^[a-f0-9]{32}$/);
  const url = `/api/v1/assets/${asset}`;
  expect((await page.request.get(url)).status()).toBe(200);
  const anonymous = await browser.newContext({ baseURL });
  try {
    expect((await anonymous.request.get(url)).status()).toBe(401);
  } finally { await anonymous.close(); }
  await expect(page.getByText('Development preview')).toBeVisible();
  await page.getByRole('button', { name: 'Preview', exact: true }).click();
  await expect(page.getByRole('dialog').getByRole('img', { name: 'Generated design preview' })).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('button', { name: 'Preview', exact: true })).toBeFocused();
  const download = page.waitForEvent('download');
  await page.getByRole('link', { name: 'Download', exact: true }).click();
  expect(await (await download).failure()).toBeNull();
  await page.getByRole('button', { name: 'Save design as version' }).click();
  await expect(page.getByText('Saved as version 1.')).toBeVisible();
  await page.reload();
  await expect(page.getByRole('img', { name: 'Variation 1', exact: true })).toBeVisible();
  await page.getByRole('link', { name: 'Open in editor' }).click();
  await expect(page).toHaveURL(new RegExp(`/editor.*${project}`));
  await page.getByRole('button', { name: 'Add text' }).click();
  await page.getByLabel('Layer text').fill('Opening Night');
  await page.getByRole('button', { name: 'Undo' }).click();
  await expect(page.getByLabel('Layer text')).not.toHaveValue('Opening Night');
  await page.getByRole('button', { name: 'Redo' }).click();
  await expect(page.getByLabel('Layer text')).toHaveValue('Opening Night');
  await page.getByRole('button', { name: 'Save design' }).click();
  await expect(page.getByText('Design saved.')).toBeVisible();
  await page.reload();
  await expect(page.getByRole('button', { name: /Opening Night/ })).toBeVisible();
  await page.getByRole('link', { name: 'Overview', exact: true }).click();
  await expect(page.getByRole('link', { name: 'Open Launch campaign', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Sign out' }).click();
  await expect(page.getByRole('heading', { name: 'Sign in to CoD AI' })).toBeVisible();
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password', { exact: true }).fill(password);
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Workspace overview' })).toBeVisible();
});

test('version upload, scoped guest review, revision approval, comparison and restore', async ({ page, browser, baseURL }) => {
  await register(page);
  const project = await createProject(page, 'Brand review');
  await page.getByRole('button', { name: 'Upload version' }).click();
  const modal = page.getByRole('dialog', { name: 'Upload project version' });
  await modal.getByLabel('Design file').setInputFiles({ name: 'draft.png', mimeType: 'image/png', buffer: image });
  await modal.getByLabel('Version label').fill('First draft');
  await modal.getByRole('button', { name: 'Upload version' }).click();
  await expect(page.getByText('Version uploaded.')).toBeVisible();
  await page.getByRole('button', { name: 'Reviews', exact: true }).click();
  await page.getByRole('button', { name: 'Create private review link' }).click();
  const url = await page.getByLabel('Private review URL').inputValue();
  const guest = await browser.newContext({ baseURL });
  try {
    expect((await guest.request.get(`/api/v1/projects/${project}`)).status()).toBe(401);
    const review = await guest.newPage();
    await review.goto(url);
    await expect(review.getByRole('img', { name: 'Design shared for review' })).toBeVisible();
    await review.getByLabel('Written feedback (optional)').fill('Make the title easier to read.');
    await review.getByRole('button', { name: 'Submit feedback' }).click();
    await expect(review.getByText('Thanks. Your feedback was submitted to the project owner.')).toBeVisible();
    await review.goto('/review/' + 'x'.repeat(32));
    await expect(review.getByRole('heading', { name: 'Review unavailable' })).toBeVisible();
  } finally { await guest.close(); }
  await page.goto(`/projects/${project}?tab=reviews`);
  await expect(page.getByText('Make the title easier to read.', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Build / refresh change list' }).click();
  await page.getByRole('button', { name: 'Accept instruction' }).first().click();
  await page.getByRole('button', { name: 'Generate approved revision' }).click();
  await expect(page.getByRole('link', { name: 'Preview generated revision' })).toBeVisible();
  await page.getByRole('button', { name: 'Save as a new version' }).click();
  await expect(page.getByLabel('Compare with current')).toBeVisible();
  await page.getByRole('button', { name: 'Before and after' }).click();
  await expect(page.getByRole('slider', { name: 'Before and after split' })).toBeVisible();
  await page.getByLabel('Design version').selectOption({ label: 'v1 · First draft' });
  await page.getByRole('button', { name: 'Restore v1' }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Restore version' }).click();
  await expect(page.getByText('Version 1 restored.')).toBeVisible();
});

test('session service outage, invalid credentials, expiration and inaccessible records', async ({ page }) => {
  await page.route('**/api/v1/users/me', (route) => fault(route, 503, 'SERVICE_UNAVAILABLE', 'Unavailable.'), { times: 1 });
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Workspace unavailable' })).toBeVisible();
  await page.getByRole('button', { name: 'Try again' }).click();
  await expect(page.getByRole('heading', { name: 'Sign in to CoD AI' })).toBeVisible();
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(page.getByLabel('Email')).toBeFocused();
  await page.getByLabel('Email').fill('unknown@example.com');
  await page.getByLabel('Password', { exact: true }).fill('invalid password');
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(page.locator('main').getByRole('alert')).toContainText('Email or password is incorrect.');
  await register(page);
  await page.goto('/projects/' + 'f'.repeat(32));
  await expect(page.getByRole('heading', { name: 'Project unavailable' })).toBeVisible();
  await page.goto('/assets?asset=' + 'f'.repeat(32));
  await expect(page.getByRole('dialog').getByText('Preview unavailable')).toBeVisible();
  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: 'Upload image' }).click();
  const upload = page.getByRole('dialog');
  await upload.getByLabel('Image file').setInputFiles({ name: 'broken.png', mimeType: 'image/png', buffer: Buffer.from('not a PNG') });
  await upload.getByRole('button', { name: 'Upload image' }).click();
  await expect(upload.getByRole('alert')).toBeVisible();
  await page.keyboard.press('Escape');
  await page.context().clearCookies();
  await page.getByRole('link', { name: 'Projects', exact: true }).click();
  await expect(page.getByText('Your session ended. Sign in to continue.')).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Sign in to CoD AI' })).toBeVisible();
});

test('queued progress survives reload, polls after interrupted SSE, and retries a failed job', async ({ page }) => {
  await register(page);
  await page.goto('/studio');
  await expect(page.getByRole('heading', { name: 'Start a concept' })).toBeVisible();
  const id = '1'.repeat(32);
  const job = { id, kind: 'generate', attempt: 1, state: 'PENDING', created_at: '2026-01-01T12:00:00Z' };
  let accepted = false;
  let retry = false;
  let streams = 0;
  const keys: string[] = [];
  let message = '';
  const source = await page.request.post('/api/v1/assets', { headers, multipart: { file: { name: 'test.png', mimeType: 'image/png', buffer: image } } });
  const asset = (await source.json()).asset_id;
  const brief = { subject: 'Cover', style: 'Minimalist' };
  await page.route('**/api/v1/chat', async (route) => {
    keys.push(route.request().headers()['idempotency-key']);
    message = route.request().postDataJSON().message;
    if (keys.length === 1) return fault(route, 429, 'QUEUE_FULL', 'Queue full.');
    if (keys.length === 2) return fault(route, 504, 'TIMEOUT', 'Request timed out.');
    accepted = true;
    await route.fulfill({ status: 202, json: { job, brief, is_complete: true, reply: 'Generation queued.' } });
  });
  await page.route('**/api/v1/conversations/studio', (route) => route.fulfill({ json: {
    brief, revision: Number(accepted), messages: accepted ? [{ revision: 1, user_message: message, reply: 'Generation queued.', job_id: id }] : [],
  } }));
  let reads = 0;
  await page.route(`**/api/v1/jobs/${id}`, (route) => route.fulfill({ json: {
    ...job, state: retry ? 'COMPLETED' : ++reads <= 2 ? 'PROCESSING' : 'FAILED',
    progress: { completed: 1, total: 2 },
    ...(reads > 2 && !retry ? { error: { code: 'PROVIDER_ERROR', message: 'Generation service could not finish.', retryable: true } } : {}),
  } }));
  await page.route(`**/api/v1/jobs/${id}/events`, (route) => {
    streams++;
    return route.fulfill({ contentType: 'text/event-stream', body: ': stream interrupted\n\n' });
  });
  await page.route(`**/api/v1/jobs/${id}/retry`, (route) => {
    retry = true;
    return route.fulfill({ status: 202, json: { job: { ...job, state: 'RETRYING' } } });
  });
  await page.route(`**/api/v1/jobs/${id}/result`, (route) => route.fulfill({ json: { generated_image_urls: [asset], mock: true } }));
  const prompt = page.getByRole('textbox', { name: 'Design prompt' });
  const send = page.getByRole('button', { name: 'Send', exact: true });
  await prompt.fill('A minimalist cover for a field guide.');
  await send.click();
  await expect(page.locator('main').getByRole('alert')).toContainText('The queue is full');
  await send.click();
  await expect(page.locator('main').getByRole('alert')).toContainText('The request timed out');
  await send.click();
  await expect(page.getByRole('progressbar', { name: 'Generation progress' })).toBeVisible();
  await page.reload();
  await expect(page.getByText(message, { exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Retry job' })).toBeVisible();
  expect(streams).toBeGreaterThan(0);
  expect(reads).toBeGreaterThan(2);
  expect(new Set(keys).size).toBe(1);
  await page.getByRole('button', { name: 'Retry job' }).click();
  await expect(page.getByRole('img', { name: 'Variation 1', exact: true })).toBeVisible();
});

test('editor save error remains recoverable and real revision conflicts preserve local work', async ({ page }) => {
  await register(page);
  const project = await createProject(page, 'Editor recovery');
  await page.getByRole('link', { name: 'Edit design' }).click();
  const route = `**/api/v1/projects/${project}/editor`;
  const url = `/api/v1/projects/${project}/editor`;
  await page.getByRole('button', { name: 'Add text' }).click();
  await page.getByLabel('Layer text').fill('Recover me');
  await page.route(route, (request) => fault(request, 503, 'SERVICE_UNAVAILABLE', 'Unavailable.'), { times: 1 });
  await page.getByRole('button', { name: 'Save design' }).click();
  await expect(page.locator('main').getByRole('alert')).toBeVisible();
  await page.getByRole('button', { name: 'Retry save' }).click();
  await expect(page.getByText('Design saved.')).toBeVisible();
  const { document, revision } = await (await page.request.get(url)).json();
  expect((await page.request.put(url, { headers, data: { document, expected_revision: revision } })).status()).toBe(200);
  await page.getByLabel('Layer text').fill('Local changes');
  await page.getByRole('button', { name: 'Save design' }).click();
  await expect(page.locator('main').getByRole('alert')).toContainText('This design was updated elsewhere.');
  await expect(page.getByLabel('Layer text')).toHaveValue('Local changes');
  await page.getByRole('button', { name: 'Reload latest' }).click();
  await page.getByRole('button', { name: 'Discard edits and reload' }).click();
  await expect(page.getByRole('button', { name: /Recover me/ })).toBeVisible();
});

test('navigation, themes, responsive widths and WCAG A/AA checks', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Sign in to CoD AI' })).toBeVisible();
  const audit = async (surface: string) => {
    const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze();
    expect(results.violations.map(({ id, nodes }) => ({ id, targets: nodes.map((node) => node.target) })), surface).toEqual([]);
  };
  await audit('sign in');
  await register(page);
  await audit('workspace overview');
  await page.keyboard.press('Control+k');
  await expect(page.getByRole('searchbox').or(page.getByLabel('Search the workspace'))).toBeFocused();
  await page.getByLabel('Search the workspace').fill('brand');
  await page.getByRole('dialog').getByRole('link', { name: 'Brand Kits' }).click();
  await expect(page.getByRole('heading', { name: 'Brand kits' })).toBeVisible();
  await page.getByRole('link', { name: 'Settings', exact: true }).click();
  await page.getByRole('button', { name: 'Dark', exact: true }).click();
  await page.reload();
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
  await audit('dark settings');
  await page.getByRole('button', { name: 'System', exact: true }).click();
  await page.emulateMedia({ colorScheme: 'dark' });
  await expect(page.locator('html')).toHaveCSS('color-scheme', 'dark');
  await page.getByRole('button', { name: 'Light', exact: true }).click();
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light');
  await page.getByRole('link', { name: 'AI Studio' }).click();
  for (const width of [360, 390, 768, 1024, 1280, 1440, 1920]) {
    await page.setViewportSize({ width, height: 900 });
    await expect(page.getByLabel('Design prompt')).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
  }
  await page.setViewportSize({ width: 390, height: 844 });
  await audit('mobile studio');
  await page.getByRole('button', { name: 'Open navigation' }).click();
  await expect(page.getByRole('dialog', { name: 'CoD AI workspace' })).toBeVisible();
  await page.getByRole('dialog').getByRole('link', { name: 'Assets' }).click();
  await expect(page.getByRole('heading', { name: 'Assets', exact: true })).toBeVisible();
});

test('brand kit context, standalone design review, and reversible asset archive', async ({ page }) => {
  await register(page);
  const kit = await page.request.post('/api/v1/brand-kits', { headers, data: { name: 'Field Notes', palette: ['#265540'] } });
  expect(kit.status()).toBe(201);
  await page.getByRole('link', { name: 'AI Studio' }).click();
  await page.getByRole('combobox', { name: 'Brand kit' }).selectOption({ label: 'Field Notes' });
  await page.getByLabel('Design prompt').fill('Create a minimalist red poster for an independent magazine.');
  await page.getByRole('button', { name: 'Send', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Design variations' })).toBeVisible();
  await expect(page.getByText(/Field Notes\. Palette/)).toBeVisible();
  await page.getByText('More actions', { exact: true }).click();
  await page.getByRole('button', { name: 'Review design', exact: true }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Review image' }).click();
  await expect(page.getByRole('dialog').getByText('Development review', { exact: true })).toBeVisible();
  await page.keyboard.press('Escape');
  await page.getByRole('link', { name: 'Assets', exact: true }).click();
  await page.getByRole('button', { name: 'Archive asset', exact: true }).first().click();
  await page.getByRole('dialog').getByRole('button', { name: 'Archive asset', exact: true }).click();
  await page.getByRole('button', { name: 'Archived', exact: true }).click();
  await page.getByRole('button', { name: 'Restore asset', exact: true }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Restore asset', exact: true }).click();
  await expect(page.getByText('No archived assets')).toBeVisible();
});
