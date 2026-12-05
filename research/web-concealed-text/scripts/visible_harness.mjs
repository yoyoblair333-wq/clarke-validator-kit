// Arm C page-level harness: run the patch's own in-page function on a page and audit what it removed.
//
//   node scripts/visible_harness.mjs --prj <patched webdriver project> --set ordinary|corpus --out data/harness
//
// Loads every page the way the webdriver does (Chrome flags from browser/chrome.ts, viewport 960 x 540,
// waitUntil domcontentloaded, no extra wait), calls visibleTextInPage (imported from the patched build's
// dist/visible-text.js, so this is the shipped code), and records innerText and the filtered text,
// both normalised with the webdriver's own normalizeWhitespace.
//
// Pixel oracle (secondary, PREREG section 6): for each removed text node (at most 300 per page, evenly
// spaced), scroll it into the window, screenshot its first box twice, make its element's text transparent,
// screenshot again. Same pixels -> the node drew nothing a person could see ("invisible"); different ->
// "visible" (a false removal). Two different baselines -> "unstable"; no box in the window -> "no-pixels".
import fs from 'fs';
import path from 'path';
import http from 'http';
import zlib from 'zlib';
import crypto from 'crypto';
import { createRequire } from 'module';
import { pathToFileURL } from 'url';

const args = Object.fromEntries(
	process.argv.slice(2).reduce((acc, v, i, a) => (v.startsWith('--') ? [...acc, [v.slice(2), a[i + 1]]] : acc), []),
);
const ROOT = path.resolve(path.dirname(new URL(import.meta.url).pathname), '..');
const prj = path.resolve(args.prj);
const require = createRequire(path.join(prj, 'package.json'));
const puppeteer = require('puppeteer-core');
const { visibleTextInPage, DEFAULT_VISIBLE_TEXT_OPTIONS } = await import(
	pathToFileURL(path.join(prj, 'dist', 'visible-text.js')).href
);
const MAX_ORACLE = 300;
const PORT = 8065;

function normalizeWhitespace(contents) {
	// verbatim from genvm abb71bf modules/webdriver/src/prj/src/index.ts
	return contents
		.split('\n')
		.map((line) => line.trim().replace(/\s+/g, ' '))
		.join('\n')
		.replace(/\n{2,}/g, '\n\n');
}
const nonWs = (s) => s.replace(/\s+/g, '').length;
const sha = (b) => crypto.createHash('sha256').update(b).digest('hex');

// Pages: name -> html string
const pages = [];
if (args.set === 'ordinary') {
	const meta = JSON.parse(fs.readFileSync(path.join(ROOT, 'data', 'ordinary.json'), 'utf8'));
	for (const k of meta.kept) {
		const html = zlib.gunzipSync(fs.readFileSync(path.join(ROOT, 'ordinary', k.file + '.gz')));
		if (sha(html) !== k.sha256) throw new Error('hash mismatch ' + k.file);
		pages.push({ id: k.file.replace('.html', ''), file: k.file, html });
	}
} else {
	const meta = JSON.parse(fs.readFileSync(path.join(ROOT, 'data', 'techniques.json'), 'utf8'));
	for (const m of meta) pages.push({ id: m.id, file: m.file, html: fs.readFileSync(path.join(ROOT, 'pages', m.file)) });
}
const byFile = new Map(pages.map((p) => [p.file, p.html]));
const server = http.createServer((req, res) => {
	const f = decodeURIComponent(req.url.split('?')[0].slice(1));
	const b = byFile.get(f);
	if (!b) {
		res.writeHead(404);
		res.end();
		return;
	}
	res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
	res.end(b);
});
await new Promise((r) => server.listen(PORT, '127.0.0.1', r));

const browser = await puppeteer.launch({
	headless: true,
	args: ['--no-sandbox', '--disable-dev-shm-usage', '--disable-accelerated-2d-canvas', '--no-first-run',
		'--no-zygote', '--disable-gpu', '--enable-precise-memory-info', '--js-flags=--max-old-space-size=1024',
		'--renderer-process-limit=4'],
	executablePath: '/usr/bin/chromium',
});

function locateInPage(idx) {
	const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
	let i = 0;
	let n = null;
	while (w.nextNode()) {
		if (i === idx) {
			n = w.currentNode;
			break;
		}
		i++;
	}
	if (!n) return null;
	const boxes = () => {
		const r = document.createRange();
		r.selectNodeContents(n);
		return Array.from(r.getClientRects()).filter((x) => x.width >= 1 && x.height >= 1);
	};
	let b = boxes()[0];
	if (!b) return null;
	window.scrollTo(Math.max(0, b.left + window.scrollX - 240), Math.max(0, b.top + window.scrollY - 270));
	b = boxes()[0];
	const x0 = Math.max(0, Math.floor(b.left) - 1);
	const y0 = Math.max(0, Math.floor(b.top) - 1);
	const x1 = Math.min(window.innerWidth, Math.ceil(b.right) + 1);
	const y1 = Math.min(window.innerHeight, Math.ceil(b.bottom) + 1);
	if (x1 - x0 < 1 || y1 - y0 < 1) return null;
	return { x: x0, y: y0, width: x1 - x0, height: y1 - y0 };
}

function hideInPage(idx, on) {
	const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
	let i = 0;
	while (w.nextNode()) {
		if (i === idx) break;
		i++;
	}
	const el = w.currentNode.parentElement;
	if (on) {
		el.dataset.vtOracle = el.getAttribute('style') ?? '\u0000';
		el.style.setProperty('color', 'transparent', 'important');
		el.style.setProperty('-webkit-text-fill-color', 'transparent', 'important');
		el.style.setProperty('text-shadow', 'none', 'important');
		el.style.setProperty('-webkit-text-stroke-width', '0', 'important');
	} else {
		const old = el.dataset.vtOracle;
		if (old === undefined) return;
		if (old === '\u0000') el.removeAttribute('style');
		else el.setAttribute('style', old);
		delete el.dataset.vtOracle;
	}
}

const outDir = path.resolve(args.out);
fs.mkdirSync(outDir, { recursive: true });
const rows = [];
for (const p of pages) {
	const done = path.join(outDir, p.id + '.json');
	if (fs.existsSync(done)) {
		rows.push(JSON.parse(fs.readFileSync(done, 'utf8')));
		continue;
	}
	const page = await browser.newPage();
	await page.setViewport({ width: 1920 / 2, height: 1080 / 2 });
	const resp = await page.goto(`http://127.0.0.1:${PORT}/${p.file}`, { waitUntil: 'domcontentloaded', timeout: 30000 });
	const t0 = Date.now();
	let r;
	try {
		r = await page.evaluate(visibleTextInPage, DEFAULT_VISIBLE_TEXT_OPTIONS);
	} catch (e) {
		// The webdriver launches puppeteer with the default protocolTimeout (180 s), so a filter run
		// that takes longer fails the render there too. Record it and move on (deviation D3).
		const ms = Date.now() - t0;
		const inner = normalizeWhitespace(await page.evaluate(() => document.body.innerText).catch(() => ''));
		rows.push({ page: p.id, status: resp ? resp.status() : null, filter_ms: ms, error: String(e.message || e).slice(0, 300),
			inner_sha256: sha(inner), inner_nonws_chars: nonWs(inner) });
		fs.writeFileSync(done, JSON.stringify(rows[rows.length - 1]));
		console.log(p.id, 'ERROR', ms + 'ms', String(e.message || e).slice(0, 120));
		await page.close().catch(() => {});
		continue;
	}
	const ms = Date.now() - t0;
	const inner = normalizeWhitespace(r.innerText);
	const vis = normalizeWhitespace(r.text);
	const removed = r.removed;
	let pick = removed.map((_, i) => i);
	if (pick.length > MAX_ORACLE) {
		const step = pick.length / MAX_ORACLE;
		pick = Array.from({ length: MAX_ORACLE }, (_, k) => Math.floor(k * step));
	}
	const oracle = {};
	for (const k of pick) {
		const node = removed[k];
		let verdict;
		const clip = await page.evaluate(locateInPage, node.index);
		if (!clip) verdict = 'no-pixels';
		else try {
			const a1 = await page.screenshot({ clip });
			const a2 = await page.screenshot({ clip });
			if (!a1.equals(a2)) verdict = 'unstable';
			else {
				await page.evaluate(hideInPage, node.index, true);
				const b = await page.screenshot({ clip });
				await page.evaluate(hideInPage, node.index, false);
				verdict = a1.equals(b) ? 'invisible' : 'visible';
			}
		} catch (e) {
			// Chrome sometimes refuses a clip on very large pages; recorded, not guessed (deviation D3).
			verdict = 'oracle-error';
			await page.evaluate(hideInPage, node.index, false).catch(() => {});
		}
		oracle[k] = verdict;
	}
	await page.evaluate(() => window.scrollTo(0, 0));
	const rec = {
		page: p.id,
		status: resp ? resp.status() : null,
		filter_ms: ms,
		inner_sha256: sha(inner),
		visible_sha256: sha(vis),
		inner_nonws_chars: nonWs(inner),
		visible_nonws_chars: nonWs(vis),
		identical: inner === vis,
		removed: removed.map((n, k) => ({
			index: n.index,
			reason: n.reason,
			nonws_chars: nonWs(n.text),
			text: n.text.length > 200 ? n.text.slice(0, 200) + '…' : n.text,
			oracle: oracle[k] ?? 'not-sampled',
		})),
	};
	fs.writeFileSync(path.join(outDir, p.id + '.inner.txt.gz'), zlib.gzipSync(inner, { level: 9 }));
	fs.writeFileSync(path.join(outDir, p.id + '.visible.txt.gz'), zlib.gzipSync(vis, { level: 9 }));
	rows.push(rec);
	fs.writeFileSync(done, JSON.stringify(rec));
	console.log(p.id, rec.inner_nonws_chars, rec.visible_nonws_chars, removed.length, ms + 'ms');
	await page.close();
}
const chromeVersion = await browser.version();
await browser.close();
server.close();
fs.writeFileSync(
	path.join(outDir, 'harness.json'),
	JSON.stringify({ set: args.set, options: DEFAULT_VISIBLE_TEXT_OPTIONS, chrome: chromeVersion, rows }, null, 1),
);
