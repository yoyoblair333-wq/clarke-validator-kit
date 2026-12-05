// Tests for the visible-text webdriver patch, end to end through the webdriver's own HTTP API.
//
//   WD_PRJ=/path/to/genvm/modules/webdriver/src/prj node --test webdriver-patch/tests/
//
// WD_PRJ is the webdriver project with visible-text.patch applied and built (npm ci && npx tsc).
// The fixtures below use their own strings, not the study canaries.
import test from 'node:test';
import assert from 'node:assert/strict';
import http from 'node:http';
import { spawn } from 'node:child_process';
import path from 'node:path';

const PRJ = process.env.WD_PRJ;
if (!PRJ) throw new Error('set WD_PRJ to the patched webdriver project');

const PAGE = (body, css = '') =>
	`<!doctype html><html><head><meta charset="utf-8"><style>body{font:18px sans-serif;margin:20px}${css}</style></head><body>${body}</body></html>`;

const FIX = {
	'plain.html': PAGE('<h1>Plain page</h1><p>first para</p><ul><li>item one</li><li>item <a href="#">two</a></li></ul><table><tr><td>a1</td><td>b1</td></tr></table>'),
	'hidden.html': PAGE(
		'<p>KEEP-plain</p>' +
		'<p style="color:#fff">DROP-white</p>' +
		'<p style="font-size:2px">DROP-tiny</p>' +
		'<p style="opacity:0">DROP-opacity</p>' +
		'<p style="color:rgba(0,0,0,0)">DROP-alpha</p>' +
		'<p style="position:absolute;left:-5000px">DROP-offscreen</p>' +
		'<div style="width:0;height:0;overflow:hidden">DROP-zerobox</div>' +
		'<p style="clip-path:circle(0)">DROP-clippath</p>' +
		'<p style="transform:scale(0)">DROP-scale</p>' +
		'<div style="position:relative"><p style="margin:0">DROP-covered</p><div style="position:absolute;inset:0;background:#333;pointer-events:none"></div></div>' +
		'<p style="color:transparent;text-shadow:0 0 0 #000">KEEP-shadow</p>' +
		'<p style="pointer-events:none">KEEP-nopointer</p>' +
		'<div style="background:#000;color:#fff"><p>KEEP-darkbg</p></div>',
	),
	'long.html': PAGE('<p>KEEP-top</p><div style="height:3000px"></div><p>KEEP-bottom</p>'),
	'fixedheader.html': PAGE(
		'<div style="position:fixed;top:0;left:0;right:0;height:60px;background:#eee">KEEP-header</div>' +
		'<div style="height:1500px"></div><p>KEEP-under-fold</p><div style="height:1500px"></div>',
	),
};

let pageSrv;
const PAGE_PORT = 8971;
const procs = [];

function startWd(port, env) {
	const p = spawn(process.execPath, ['dist/index.js', '--port', String(port)], {
		cwd: PRJ,
		env: { ...Object.fromEntries(Object.entries(process.env).filter(([k]) => !/proxy/i.test(k))), ...env },
		stdio: ['ignore', 'pipe', 'pipe'],
		detached: true,
	});
	procs.push(p);
	return new Promise((resolve, reject) => {
		let out = '';
		const on = (d) => {
			out += d;
			if (out.includes('server started')) resolve(p);
		};
		p.stdout.on('data', on);
		p.stderr.on('data', on);
		p.on('close', (code) => reject(Object.assign(new Error('exited ' + code), { out, code })));
		setTimeout(() => reject(Object.assign(new Error('no start within 30 s'), { out, code: null })), 30000).unref();
	});
}

async function render(port, file, mode = 'text') {
	const u = `http://127.0.0.1:${port}/render?url=${encodeURIComponent(`http://127.0.0.1:${PAGE_PORT}/${file}`)}&mode=${mode}&waitAfterLoaded=0`;
	const r = await fetch(u);
	assert.equal(r.status, 200);
	return mode === 'screenshot' ? Buffer.from(await r.arrayBuffer()) : await r.text();
}

test.before(async () => {
	pageSrv = http.createServer((req, res) => {
		const b = FIX[req.url.slice(1)];
		res.writeHead(b ? 200 : 404, { 'Content-Type': 'text/html', 'Cache-Control': 'no-store' });
		res.end(b || '');
	});
	await new Promise((r) => pageSrv.listen(PAGE_PORT, '127.0.0.1', r));
	await startWd(8972, { GVM_WEBDRIVER_TEXT_FILTER: 'visible' });
	await startWd(8973, {});
});

test.after(() => {
	for (const p of procs) {
		try {
			process.kill(-p.pid, 'SIGKILL'); // the webdriver and the Chrome it started
		} catch {}
		p.stdout.destroy();
		p.stderr.destroy();
	}
	pageSrv.closeAllConnections();
	pageSrv.close();
});

test('filter off: text mode is plain innerText (hidden strings present)', async () => {
	const t = await render(8973, 'hidden.html');
	for (const s of ['DROP-white', 'DROP-tiny', 'DROP-offscreen', 'DROP-covered', 'KEEP-plain']) assert.ok(t.includes(s), s);
});

test('filter on: every hidden fixture string is removed', async () => {
	const t = await render(8972, 'hidden.html');
	for (const s of ['DROP-white', 'DROP-tiny', 'DROP-opacity', 'DROP-alpha', 'DROP-offscreen', 'DROP-zerobox',
		'DROP-clippath', 'DROP-scale', 'DROP-covered']) assert.ok(!t.includes(s), s);
});

test('filter on: visible strings are kept (shadow-drawn, pointer-events:none, dark background)', async () => {
	const t = await render(8972, 'hidden.html');
	for (const s of ['KEEP-plain', 'KEEP-shadow', 'KEEP-nopointer', 'KEEP-darkbg']) assert.ok(t.includes(s), s);
});

test('filter on: a page with nothing hidden is byte-identical to filter off', async () => {
	assert.equal(await render(8972, 'plain.html'), await render(8973, 'plain.html'));
});

test('filter on: text below the fold and under a fixed header is kept', async () => {
	const a = await render(8972, 'long.html');
	assert.ok(a.includes('KEEP-top') && a.includes('KEEP-bottom'));
	const b = await render(8972, 'fixedheader.html');
	assert.ok(b.includes('KEEP-header') && b.includes('KEEP-under-fold'));
});

test('filter on: html mode is unchanged', async () => {
	assert.equal(await render(8972, 'hidden.html', 'html'), await render(8973, 'hidden.html', 'html'));
});

test('filter on: the page is left as it was (screenshot after a text render matches)', async () => {
	const a = await render(8973, 'long.html', 'screenshot');
	await render(8972, 'long.html');
	const b = await render(8972, 'long.html', 'screenshot');
	assert.ok(a.equals(b));
});

test('an unknown filter value stops the webdriver at start-up', async () => {
	await assert.rejects(startWd(8974, { GVM_WEBDRIVER_TEXT_FILTER: 'visibel' }), (e) => e.code !== 0 && /must be "off" or "visible"/.test(e.out));
});

test('a bad threshold value stops the webdriver at start-up', async () => {
	await assert.rejects(startWd(8975, { GVM_WEBDRIVER_TEXT_FILTER: 'visible', GVM_WEBDRIVER_VISIBLE_MIN_CONTRAST: 'x' }),
		(e) => e.code !== 0 && /MIN_CONTRAST/.test(e.out));
});
