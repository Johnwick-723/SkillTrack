import chromiumPkg from '@sparticuz/chromium';
import puppeteer from 'puppeteer-core';
const chromium = chromiumPkg.default || chromiumPkg;
const BASE = 'http://127.0.0.1:8000';
const OUT = '/home/claude/browser/shots56';
const results = [];
const errors = [];
const ok = (name, pass, detail = '') => { results.push({ name, pass, detail }); console.log(`${pass ? 'PASS' : 'FAIL'} ${name}${detail ? ' :: ' + detail : ''}`); };
const wait = (ms) => new Promise((r) => setTimeout(r, ms));

const browser = await puppeteer.launch({ executablePath: await chromium.executablePath(), args: chromium.args, headless: true, defaultViewport: null });
const page = await (await browser.createBrowserContext()).newPage();
await page.setViewport({ width: 1440, height: 900, deviceScaleFactor: 1 });
page.on('pageerror', (e) => errors.push('pageerror: ' + e.message));
page.on('console', (m) => { if (m.type() === 'error' && !/403/.test(m.text())) errors.push('console: ' + m.text()); });

async function go(path) { const r = await page.goto(BASE + path, { waitUntil: 'networkidle0' }); return r.status(); }
async function shot(name) { await wait(1200); await page.screenshot({ path: `${OUT}/${name}.png` }); }

// ---- Sign in (light, the default for a first-time user)
await page.goto(BASE + '/accounts/login/', { waitUntil: 'networkidle0' });
ok('default theme is light for first-time visitor', await page.$eval('html', (h) => h.dataset.theme) === 'light');
await page.type('#id_username', 'Giri'); await page.type('#id_password', 'demo-giri-1');
await Promise.all([page.waitForNavigation({ waitUntil: 'networkidle0' }), page.click('form[action="/accounts/login/"] button[type="submit"]')]);
ok('login lands on dashboard', page.url().endsWith('/dashboard/'), page.url());

// ---- Labs: upload, checklist, notes, submit
ok('labs index HTTP 200', (await go('/labs/')) === 200);
await shot('labs-index-light');
await page.evaluate(() => document.querySelector('a[href^="/labs/"][href$="/"]').scrollIntoView());
const labHref = await page.$eval('a[href^="/labs/"]:not([href="/labs/"])', (a) => a.getAttribute('href'));
await go(labHref);
const fileInput = await page.$('input[type="file"]');
await fileInput.uploadFile('/tmp/solution.py');
const ticks = await page.$$('.assessment-form input[type="checkbox"], form[enctype] input[type="checkbox"]');
for (const box of ticks) { await box.evaluate((b) => b.click()); }
await page.type('textarea[name="implementation_notes"]', 'Implemented the parser with validation and wrote the tests.');
await Promise.all([page.waitForNavigation({ waitUntil: 'networkidle0' }), page.click('form[enctype] button[type="submit"]')]);
let body = await page.evaluate(() => document.body.innerText);
ok('upload saved and history shows the file', body.includes('solution.py'), body.includes('Submission saved') ? 'saved message shown' : '');
ok('labels say self-attested, never verified', /Self-attested/.test(body) && !/verified/i.test(body.replace(/not independently verified/i, '')));
const downloadHref = await page.$eval('a[href*="/labs/submissions/"]', (a) => a.getAttribute('href'));
const headers = await page.evaluate(async (href) => { const r = await fetch(href, { credentials: 'same-origin' }); return { type: r.headers.get('content-type'), disp: r.headers.get('content-disposition'), nosniff: r.headers.get('x-content-type-options'), cache: r.headers.get('cache-control'), csp: r.headers.get('content-security-policy'), body: await r.text() }; }, downloadHref);
ok('download is an attachment, never inline', /attachment/.test(headers.disp || ''), headers.disp);
ok('download served as octet-stream', headers.type === 'application/octet-stream', headers.type);
ok('download sends nosniff and no-store', headers.nosniff === 'nosniff' && /no-store/.test(headers.cache), `${headers.nosniff} / ${headers.cache}`);
ok('download content matches upload', headers.body.includes('hello from a lab'));
await shot('lab-detail-light');
// Resubmit: history keeps both versions
const versionsBefore = await page.$$eval('.review li', (els) => els.length);
await page.reload({ waitUntil: 'networkidle0' });
await (await page.$('input[type="file"]')).uploadFile('/tmp/solution.py');
for (const box of await page.$$('form[enctype] input[type="checkbox"]')) { await box.evaluate((b) => b.click()); }
await page.type('textarea[name="implementation_notes"]', 'Second version with a fix to the edge case handling.');
await Promise.all([page.waitForNavigation({ waitUntil: 'networkidle0' }), page.click('form[enctype] button[type="submit"]')]);
const versions = await page.$$eval('.review li', (els) => els.length);
ok('resubmission adds one version to the history', versions === versionsBefore + 1, `${versionsBefore} -> ${versions} versions`);
ok('resubmission marked as replacing earlier version', (await page.evaluate(() => document.body.innerText)).includes('replaces an earlier version'));

// ---- Goals: create, add a course target, check it calculates
await go('/goals/');
await page.type('input[name="title"]', 'Core Python foundation');
await page.type('textarea[name="description"]', 'Pass every tier and submit a lab.');
await Promise.all([page.waitForNavigation({ waitUntil: 'networkidle0' }), page.click('form[action$="/goals/new/"] button[type="submit"], form[action="/goals/new/"] button[type="submit"]')]);
ok('goal created and detail opened', /\/goals\/\d+\//.test(page.url()), page.url());
await page.select('select[name="kind"]', 'course');
await page.select('select[name="course"]', await page.$eval('select[name="course"] option:nth-child(2)', (o) => o.value));
await Promise.all([page.waitForNavigation({ waitUntil: 'networkidle0' }), page.click('form[action*="/targets/add/"] button[type="submit"]')]);
body = await page.evaluate(() => document.body.innerText);
ok('course target added and calculated', /levels passed/.test(body), (body.match(/Overall progress[\s\S]{0,80}/) || [''])[0].replace(/\n/g, ' '));
ok('incomplete goal never shows 100', !/^100\.0%/m.test(body) && !/\b100\.0%/.test(body.split('Overall progress')[1] || ''));
await shot('goal-detail-light');
await go('/goals/');
await shot('goals-index-light');

// ---- Planner: add a block and complete it as meaningful
await go('/planner/');
const tomorrow = await page.evaluate(() => {
  const d = new Date(Date.now() + 24 * 3600 * 1000);
  return d.toISOString().slice(0, 10);
});
await page.type('input[name="title"]', 'Lab practice session');
await page.$eval('input[name="day"]', (el, v) => { el.value = v; }, tomorrow);
await page.$eval('input[name="start"]', (el) => { el.value = '09:00'; });
await page.$eval('input[name="end"]', (el) => { el.value = '10:30'; });
await Promise.all([page.waitForNavigation({ waitUntil: 'networkidle0' }), page.click('form[action$="/planner/blocks/new/"] button[type="submit"]')]);
body = await page.evaluate(() => document.body.innerText);
ok('planner block created', body.includes('Lab practice session'));
await page.evaluate(() => { document.querySelector('input[name="is_meaningful"]').click(); });
await Promise.all([page.waitForNavigation({ waitUntil: 'networkidle0' }), page.click('form[action*="/complete/"] button[type="submit"]')]);
body = await page.evaluate(() => document.body.innerText);
ok('meaningful completion confirmed to learner', body.includes('counts toward your activity') || body.includes('Counts toward activity'));
await shot('planner-light');
await go('/progress/'); await shot('progress-light');
await go('/skills/'); await shot('skills-light');

// ---- Theme: toggle to dark, persist across reload and navigation
await go('/dashboard/');
await page.click('[data-theme-toggle]');
await wait(500);
ok('toggle switches page to dark immediately', await page.$eval('html', (h) => h.dataset.theme) === 'dark');
await page.reload({ waitUntil: 'networkidle0' });
ok('dark theme persists after reload (server-rendered, no flash)', await page.$eval('html', (h) => h.dataset.theme) === 'dark');
ok('dark theme persists across navigation', (await go('/courses/')) === 200 && await page.$eval('html', (h) => h.dataset.theme) === 'dark');
const profileTheme = await page.evaluate(async () => (await fetch('/profile/', { credentials: 'same-origin' })).status);
ok('profile page still reachable in dark mode', profileTheme === 200);

const darkPages = [
  ['/dashboard/', 'dashboard-dark'], ['/courses/', 'courses-dark'], ['/courses/core-python/assess/easy/', 'assessment-dark'],
  ['/roadmap/core-python/', 'roadmap-dark'], ['/labs/', 'labs-index-dark'], ['/goals/', 'goals-index-dark'],
  ['/planner/', 'planner-dark'], ['/progress/', 'progress-dark'], ['/skills/', 'skills-dark'],
];
for (const [path, name] of darkPages) {
  const status = await go(path);
  ok(`dark ${path} renders`, status === 200 && await page.$eval('html', (h) => h.dataset.theme) === 'dark', `HTTP ${status}`);
  await shot(name);
}

// ---- Sign out, then the sign-in page in dark mode
await page.evaluate(() => document.querySelector('.topbar form[action$="/logout/"] button').click());
await wait(1500);
await go('/accounts/login/');
await shot('login-dark');
ok('sign-in page follows the saved dark theme', await page.$eval('html', (h) => h.dataset.theme) === 'dark');

console.log('\nconsole/page errors:', errors.length ? errors : 'none');
console.log(`SUMMARY ${results.filter((r) => r.pass).length}/${results.length} checks passed`);
await browser.close();
