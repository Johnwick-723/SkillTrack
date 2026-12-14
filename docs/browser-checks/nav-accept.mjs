import chromiumPkg from '@sparticuz/chromium';
import puppeteer from 'puppeteer-core';
const chromium = chromiumPkg.default || chromiumPkg;
const BASE = 'http://127.0.0.1:8000';
const results = []; const errors = [];
const ok = (name, pass, detail = '') => { results.push(pass); console.log(`${pass ? 'PASS' : 'FAIL'} ${name}${detail ? ' :: ' + detail : ''}`); };
const browser = await puppeteer.launch({ executablePath: await chromium.executablePath(), args: chromium.args, headless: true, defaultViewport: null });
const page = await (await browser.createBrowserContext()).newPage();
await page.setViewport({ width: 1440, height: 900 });
page.on('pageerror', (e) => errors.push(e.message));
page.on('console', (m) => { if (m.type() === 'error' && !/403/.test(m.text())) errors.push(m.text()); });

// Animations that belong to the shell (sidebar, topbar, app/page wrappers). Must always be zero.
const SHELL_TARGETS = '.app, .sidebar, .topbar, .main, .content, .page-header, .auth';
async function shellAnimations() {
  return page.evaluate((sel) => document.getAnimations().filter((a) => {
    const t = a.effect && a.effect.target;
    return t && t.closest && t.matches && (t.matches(sel) || t.closest('.sidebar, .topbar'));
  }).length, SHELL_TARGETS);
}
async function moduleAnimations() {
  return page.evaluate(() => document.getAnimations().map((a) => a.animationName || a.transitionProperty || '').filter(Boolean));
}
async function visit(path) { await page.goto(BASE + path, { waitUntil: 'networkidle0' }); }

// Sign in
await page.goto(BASE + '/accounts/login/', { waitUntil: 'networkidle0' });
await page.type('#id_username', 'Giri'); await page.type('#id_password', 'demo-giri-1');
await Promise.all([page.waitForNavigation({ waitUntil: 'networkidle0' }), page.click('form[action="/accounts/login/"] button[type="submit"]')]);

// Sidebar items, read from the page itself
const items = await page.$$eval('.sidebar .nav__link', (els) => els.map((a) => ({ href: a.getAttribute('href'), label: a.textContent.trim() })));
ok('sidebar exposes the learner modules', items.length === 9, items.map((i) => i.label).join(', '));

// 1. Click every sidebar item repeatedly. After each switch: no shell animation, content immediately at full opacity.
let shellFailures = 0; const seenAnimations = {};
const sequence = [];
for (let round = 0; round < 3; round++) for (const it of items) sequence.push(it);
// Named transitions the brief lists
const named = ['/dashboard/', '/courses/', '/planner/', '/progress/', '/roadmap/'];
for (const it of sequence) {
  const target = await page.$(`.sidebar .nav__link[href="${it.href}"]`);
  await Promise.all([page.waitForNavigation({ waitUntil: 'load' }), target.click()]);
  const probe = await page.evaluate(() => {
    const c = document.querySelector('.content');
    const cs = getComputedStyle(c);
    const shell = ['.app', '.sidebar', '.topbar', '.main', '.content'].map((s) => document.querySelector(s));
    const transforms = shell.filter(Boolean).map((el) => getComputedStyle(el).transform).filter((t) => t !== 'none');
    return { opacity: cs.opacity, contentTransform: cs.transform, transforms };
  });
  const n = await shellAnimations();
  if (n > 0 || probe.opacity !== '1' || probe.transforms.length) shellFailures++;
  await page.waitForNetworkIdle({ idleTime: 150 }).catch(() => {});
  const anims = await moduleAnimations();
  seenAnimations[it.label] = [...new Set([...(seenAnimations[it.label] || []), ...anims])];
}
ok('every sidebar switch is instant: no shell animation, content at full opacity', shellFailures === 0, `${sequence.length} navigations, ${shellFailures} failures`);

// 2. Returning to the dashboard after other modules does not replay anything
await visit('/progress/');
await visit('/dashboard/');
const dashAnims = await moduleAnimations();
ok('dashboard has no animations on return', dashAnims.length === 0, dashAnims.join(',') || 'none');

// 3. Named transitions
for (const [from, to] of [['/dashboard/', '/courses/'], ['/dashboard/', '/planner/'], ['/courses/', '/progress/'], ['/planner/', '/roadmap/']]) {
  await visit(from);
  const target = await page.$(`.sidebar .nav__link[href="${to}"]`);
  await Promise.all([page.waitForNavigation({ waitUntil: 'load' }), target.click()]);
  const n = await shellAnimations();
  ok(`${from} → ${to} has no transition`, n === 0 && (await page.evaluate(() => getComputedStyle(document.querySelector('.content')).opacity)) === '1');
}

// 4. Module-specific animations still work
await visit('/progress/');
await page.waitForFunction(() => document.querySelector('.spark') && document.querySelector('.spark').classList.contains('is-drawn'), { timeout: 3000 }).catch(() => {});
ok('progress: chart drawing animation runs', await page.evaluate(() => !!document.querySelector('.spark.is-drawn')), 'spark present: ' + (await page.evaluate(() => !!document.querySelector('.spark'))));
ok('progress: summary cards float subtly', (await page.evaluate(() => document.getAnimations().some((a) => a.animationName === 'floatSubtle'))));
await new Promise((r) => setTimeout(r, 1200));
const barWidth = await page.evaluate(() => { const f = document.querySelector('[data-chart-scope] .progress__fill'); return f ? getComputedStyle(f).width : null; });
const bars = await page.$$eval('[data-chart-scope] [data-animate-to]', (els) => els.map((e) => ({ target: e.getAttribute('data-animate-to'), value: e.style.getPropertyValue('--value') })));
ok('progress: bars are driven to their calculated values', bars.length > 0 && bars.every((b) => b.value === b.target + '%'), JSON.stringify(bars.slice(0, 2)));

await visit('/roadmap/core-python/');
await page.waitForSelector('#roadmap svg .node');
ok('roadmap: node float animation runs', await page.evaluate(() => document.getAnimations().some((a) => a.animationName === 'float')));
const beforeNodes = await page.$$eval('#roadmap svg .node', (n) => n.length);
const firstModule = await page.$('#roadmap svg .node:not(.course-node)');
await firstModule.click();
await new Promise((r) => setTimeout(r, 300));
const afterNodes = await page.$$eval('#roadmap svg .node', (n) => n.length);
const entering = await page.evaluate(() => document.querySelectorAll('.node-fade.is-new').length);
ok('roadmap: expanding a node animates the revealed children', afterNodes > beforeNodes && entering > 0, `${beforeNodes} -> ${afterNodes} nodes, ${entering} entering`);
await visit('/roadmap/core-python/');
await page.waitForSelector('#roadmap svg .node');
ok('roadmap: a plain visit does not replay the entrance', (await page.evaluate(() => document.querySelectorAll('.node-fade.is-new').length)) === 0);

// 5. Reduced motion removes module animations too, and shows final values
await page.emulateMediaFeatures([{ name: 'prefers-reduced-motion', value: 'reduce' }]);
await visit('/roadmap/core-python/');
ok('reduced motion: roadmap float stops', (await page.evaluate(() => document.getAnimations().filter((a) => a.playState === 'running').length)) === 0);
await visit('/progress/');
ok('reduced motion: progress shows final values without animating', (await page.evaluate(() => document.getAnimations().filter((a) => a.playState === 'running').length)) === 0);
await page.emulateMediaFeatures([]);

// 6. Mobile drawer opens and closes without a slide
const phone = await (await browser.createBrowserContext()).newPage();
await phone.setViewport({ width: 390, height: 844 });
await phone.goto(BASE + '/accounts/login/', { waitUntil: 'networkidle0' });
await phone.type('#id_username', 'Giri'); await phone.type('#id_password', 'demo-giri-1');
await Promise.all([phone.waitForNavigation({ waitUntil: 'networkidle0' }), phone.click('form[action="/accounts/login/"] button[type="submit"]')]);
await phone.click('[data-nav-toggle]');
const drawerDuration = await phone.$eval('.sidebar', (el) => getComputedStyle(el).transitionDuration);
ok('mobile drawer has no slide transition', /^(0s)(, 0s)*$/.test(drawerDuration.replace(/\s/g, '')), drawerDuration);

console.log('\nconsole/page errors:', errors.length ? errors : 'none');
console.log('observed animations per module:');
for (const [label, list] of Object.entries(seenAnimations)) console.log(`  ${label}: ${list.join(', ') || 'none'}`);
console.log(`SUMMARY ${results.filter(Boolean).length}/${results.length} checks passed`);
await browser.close();
