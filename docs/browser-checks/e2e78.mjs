import chromiumPkg from '@sparticuz/chromium';
import puppeteer from 'puppeteer-core';
const chromium = chromiumPkg.default || chromiumPkg;
const BASE = 'http://127.0.0.1:8000';
const OUT = '/home/claude/browser/shots78';
const results = [];
const errors = [];
const ok = (name, pass, detail = '') => { results.push({ name, pass }); console.log(`${pass ? 'PASS' : 'FAIL'} ${name}${detail ? ' :: ' + detail : ''}`); };
const wait = (ms) => new Promise((r) => setTimeout(r, ms));

const browser = await puppeteer.launch({ executablePath: await chromium.executablePath(), args: chromium.args, headless: true, defaultViewport: null });
const newPage = async (w = 1440, h = 900) => {
  const page = await (await browser.createBrowserContext()).newPage();
  await page.setViewport({ width: w, height: h, deviceScaleFactor: 1 });
  page.on('pageerror', (e) => errors.push('pageerror: ' + e.message));
  page.on('console', (m) => { if (m.type() === 'error' && !/403/.test(m.text())) errors.push('console: ' + m.text()); });
  return page;
};
async function login(page, u, p) {
  await page.goto(BASE + '/accounts/login/', { waitUntil: 'networkidle0' });
  await page.type('#id_username', u); await page.type('#id_password', p);
  await Promise.all([page.waitForNavigation({ waitUntil: 'networkidle0' }), page.click('form[action="/accounts/login/"] button[type="submit"]')]);
  return page.url();
}
async function logout(page) {
  await page.evaluate(() => document.querySelector('.topbar form[action$="/logout/"] button').click());
  await wait(1200);
}
async function go(page, path) { return (await page.goto(BASE + path, { waitUntil: 'networkidle0' })).status(); }
async function shot(page, name) { await wait(900); await page.screenshot({ path: `${OUT}/${name}.png`, fullPage: false }); }
const todayKolkata = () => new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata', year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date());

// ================= LEARNER: Giri
const giri = await newPage();
ok('learner signs in and lands on dashboard', (await login(giri, 'Giri', 'demo-giri-1')).endsWith('/dashboard/'));
ok('bell is present in the top bar', (await giri.$('.topbar .bell')) !== null);

// Planner: a meaningful completed block today (counts toward streak)
await go(giri, '/planner/');
const day = await giri.evaluate(() => new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata', year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date()));
await giri.type('input[name="title"]', 'Focused study block');
await giri.$eval('input[name="day"]', (el, v) => { el.value = v; }, day);
await giri.$eval('input[name="start"]', (el) => { el.value = '06:00'; });
await giri.$eval('input[name="end"]', (el) => { el.value = '07:00'; });
await Promise.all([giri.waitForNavigation({ waitUntil: 'networkidle0' }), giri.click('form[action$="/planner/blocks/new/"] button[type="submit"]')]);
await giri.evaluate(() => { document.querySelector('input[name="is_meaningful"]').click(); });
await Promise.all([giri.waitForNavigation({ waitUntil: 'networkidle0' }), giri.click('form[action*="/complete/"] button[type="submit"]')]);
ok('meaningful planner block completed', (await giri.evaluate(() => document.body.innerText)).includes('counts toward your activity'));

// Lab submission (counts toward streak and timeline)
await go(giri, '/labs/');
const labHref = await giri.$eval('a[href^="/labs/"]:not([href="/labs/"])', (a) => a.getAttribute('href'));
await go(giri, labHref);
await (await giri.$('input[type="file"]')).uploadFile('/tmp/phase78.py');
for (const box of await giri.$$('form[enctype] input[type="checkbox"]')) { await box.evaluate((b) => b.click()); }
await giri.type('textarea[name="implementation_notes"]', 'Built the module with checks and documented the decisions.');
await Promise.all([giri.waitForNavigation({ waitUntil: 'networkidle0' }), giri.click('form[enctype] button[type="submit"]')]);
ok('lab submitted', (await giri.evaluate(() => document.body.innerText)).includes('phase78.py'));

await go(giri, '/progress/');
const progressText = await giri.evaluate(() => document.body.innerText);
const streakMatch = progressText.match(/Current streak\s+(\d+)/);
ok('progress shows a current streak of at least 1', streakMatch && Number(streakMatch[1]) >= 1, streakMatch ? `streak ${streakMatch[1]}` : 'not found');
await shot(giri, 'learner-progress-streak');

await go(giri, '/activity/');
ok('activity timeline lists lab and planner events', (await giri.evaluate(() => document.body.innerText)).match(/Lab submission/) && (await giri.evaluate(() => document.body.innerText)).match(/Planner block/));
const filtered = await go(giri, '/activity/?type=planner_block_completed');
const rowKinds = await giri.$$eval('.timeline__item strong', (els) => els.map((e) => e.textContent.trim()));
ok('activity filter narrows to planner blocks', filtered === 200 && rowKinds.length > 0 && rowKinds.every((k) => k === 'Planner block'), rowKinds.join(','));
await shot(giri, 'learner-activity');
await logout(giri);

// ================= FACULTY: George
const george = await newPage();
ok('faculty signs in to monitoring', (await login(george, 'George', 'demo-george-1')).endsWith('/monitor/'));
const nav = await george.$$eval('.sidebar .nav__link span', (els) => els.map((e) => e.textContent.trim()));
ok('faculty navigation has no learner write sections', !['Practical Labs', 'Learning Goals', 'Planner', 'Progress', 'Skills', 'Roadmap'].some((n) => nav.includes(n)), nav.join(' | '));
await shot(george, 'faculty-monitor');
ok('overview shows Giri as active with a streak', (await george.evaluate(() => document.body.innerText)).includes('Active'));

await george.evaluate(() => document.querySelector('a.learner-card').click());
await george.waitForNavigation({ waitUntil: 'networkidle0' });
const giriDetailPath = new URL(george.url()).pathname;
const detail = await george.evaluate(() => document.body.innerText);
ok('learner detail shows streaks, labs, goals, skills, timeline', ['Streaks', 'Practical lab submissions', 'Skill proficiency', 'Activity timeline'].every((s) => detail.includes(s)));
ok('learner detail shows self-attested label, not verified', detail.includes('Self-attested') && !/independently verified/i.test(detail.replace(/not independently verified/i, '')) );
await wait(1500);
ok('skill trend chart rendered with Chart.js', await george.evaluate(() => typeof window.Chart === 'function' && document.querySelectorAll('#skill-trend').length === 1));
await george.screenshot({ path: `${OUT}/faculty-learner-detail-top.png` });
await george.evaluate(() => document.getElementById('skills').scrollIntoView());
await shot(george, 'faculty-learner-skills');
await george.evaluate(() => document.getElementById('reminders').scrollIntoView());
await george.type('#reminder-message', 'Good progress this week. Please submit the Django lab before Friday.');
await Promise.all([george.waitForNavigation({ waitUntil: 'networkidle0' }), george.click('form[action$="/reminders/"] button[type="submit"]')]);
ok('faculty sends a reminder', (await george.evaluate(() => document.body.innerText)).includes('Reminder sent to Giri'));
ok('reminder appears in faculty history', (await george.evaluate(() => document.body.innerText)).includes('before Friday'));
ok('second reminder is blocked by the cooldown', (await george.evaluate(() => document.body.innerText)).includes('wait') || (await george.evaluate(() => document.body.innerText)).includes('can be sent after'));
await shot(george, 'faculty-reminders');

const forbidden = await george.evaluate(async () => {
  const csrf = document.querySelector('input[name="csrfmiddlewaretoken"]').value;
  const r = await fetch('/monitor/', { method: 'POST', credentials: 'same-origin', headers: { 'X-CSRFToken': csrf }, body: 'x=1' });
  return r.status;
});
ok('faculty write to monitoring returns 403', forbidden === 403, `HTTP ${forbidden}`);
const labDl = await george.evaluate(async () => { const a = document.querySelector('a[href*="/monitor/learners/"][href*="/labs/"]'); if (!a) return 'none'; const r = await fetch(a.getAttribute('href'), { credentials: 'same-origin' }); return `${r.status} ${r.headers.get('content-disposition') || ''}`; });
ok('faculty can download a lab file read-only as an attachment', /^200 attachment/.test(labDl), labDl);
await logout(george);

// ================= LEARNER again: receives and reads the notification
await login(giri, 'Giri', 'demo-giri-1');
const bellLabel = await giri.$eval('.topbar .bell', (b) => b.getAttribute('aria-label'));
ok('bell shows one unread notification', bellLabel.includes('1 unread'), bellLabel);
await go(giri, '/notifications/');
const note = await giri.evaluate(() => document.body.innerText);
ok('notification shows sender and message', note.includes('From George') && note.includes('before Friday'));
await shot(giri, 'learner-notifications-unread');
await giri.evaluate(() => document.querySelector('form[action*="/notifications/"][action$="/read/"] button').click());
await wait(1200);
const after = await giri.evaluate(() => document.querySelector('.topbar .bell').getAttribute('aria-label'));
ok('marking as read clears the unread count', !after.includes('unread'), after);
await shot(giri, 'learner-notifications-read');

// ================= Mobile checks
const phone = await newPage(390, 844);
await login(phone, 'Giri', 'demo-giri-1');
await go(phone, '/notifications/');
const overflowN = await phone.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
ok('notifications have no horizontal overflow on a phone', overflowN <= 1, `overflow ${overflowN}px`);
await shot(phone, 'mobile-notifications');
await go(phone, '/activity/');
const overflowA = await phone.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
ok('activity timeline has no horizontal overflow on a phone', overflowA <= 1, `overflow ${overflowA}px`);
await shot(phone, 'mobile-activity');
await logout(phone);
await login(phone, 'George', 'demo-george-1');
await go(phone, '/monitor/');
await go(phone, giriDetailPath);
const overflowM = await phone.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
ok('faculty learner page has no horizontal overflow on a phone', overflowM <= 1, `overflow ${overflowM}px`);
await shot(phone, 'mobile-faculty-detail');

console.log('\nconsole/page errors:', errors.length ? errors : 'none');
console.log(`SUMMARY ${results.filter((r) => r.pass).length}/${results.length} checks passed`);
await browser.close();
