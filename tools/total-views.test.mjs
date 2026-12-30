// Tests the built sidebar counter script and markup; run with `bash tools/test.sh` then `node --test tools/total-views.test.mjs`.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const siteRoot = '_site/scitechblog';
const fallback = '3,554+';
const endpoint = 'https://scitechblog.goatcounter.com/counter/TOTAL.json?start=2026-12-24';

function getScript(html) {
  const scripts = [...html.matchAll(/<script\b[^>]*>([\s\S]*?)<\/script>/gi)];
  const match = scripts.find((script) => script[1].includes('/counter/TOTAL.json?start='));
  assert.ok(match, 'built page contains the inline Total Views script');
  return match[1];
}

function pageMarkup(path) {
  return readFileSync(`${siteRoot}/${path}`, 'utf8');
}

function pageElement(html) {
  const match = html.match(/<span id="scitech-total-views"[^>]*>([^<]*)<\/span>/);
  assert.ok(match, 'built page contains the Total Views element');
  return { element: { textContent: match[1] } };
}

async function runScript(script, html, fetchImpl) {
  const { element } = pageElement(html);
  const addresses = [];
  const unhandled = [];
  const onUnhandled = (reason) => unhandled.push(reason);
  const previousListeners = process.listeners('unhandledRejection');
  // Keep the test runner's rejection handler from preempting this collector.
  process.removeAllListeners('unhandledRejection');
  process.on('unhandledRejection', onUnhandled);
  try {
    vm.runInNewContext(script, {
      document: { getElementById: (requestedId) => requestedId === 'scitech-total-views' ? element : null },
      fetch: (address) => {
        addresses.push(address);
        return fetchImpl(address);
      },
      Intl,
      Number
    });
    await new Promise((resolve) => setImmediate(resolve));
    await new Promise((resolve) => setImmediate(resolve));
  } finally {
    process.removeAllListeners('unhandledRejection');
    for (const listener of previousListeners) process.on('unhandledRejection', listener);
  }
  return { element, addresses, unhandled };
}

test('(a) adds usable GoatCounter counts to the saved total', async (t) => {
  const html = pageMarkup('index.html');
  const cases = [
    ['4', '3,558'],
    ['0', '3,554'],
    ['1,234', '4,788'],
    ['1\u2009234', '4,788']
  ];
  for (const [count, expected] of cases) {
    await t.test(count, async () => {
      const result = await runScript(getScript(html), html, async () => ({ json: async () => ({ count }) }));
      assert.equal(result.element.textContent, expected);
      assert.deepEqual(result.unhandled, []);
    });
  }
});

test('(b) keeps the fallback for unusable answers and handles failures', async (t) => {
  const html = pageMarkup('index.html');
  const cases = [
    ['rejected request', () => Promise.reject(new Error('blocked'))],
    ['non-JSON body', () => ({ json: () => Promise.reject(new SyntaxError('invalid JSON')) })],
    ['missing count', () => ({ json: async () => ({}) })],
    ['null body', () => ({ json: async () => null })],
    ['empty count', () => ({ json: async () => ({ count: '' }) })],
    ['fetch throws', () => { throw new Error('fetch unavailable'); }]
  ];
  for (const [label, fetchImpl] of cases) {
    await t.test(label, async () => {
      const result = await runScript(getScript(html), html, fetchImpl);
      assert.equal(result.element.textContent, fallback, 'unusable responses keep the built fallback');
      assert.deepEqual(result.unhandled, [], 'script does not leave a rejected promise or thrown error unhandled');
    });
  }
});

test('(c) requests the configured total-count address', async () => {
  const html = pageMarkup('index.html');
  const result = await runScript(getScript(html), html, async () => ({ json: async () => ({ count: '0' }) }));
  assert.deepEqual(result.addresses, [endpoint]);
});

test('(d) renders one explained Total Views box on home, post, tab, and 404 pages', () => {
  const paths = [
    'index.html',
    'posts/pytest-fixture-patterns/index.html',
    'about/index.html',
    '404.html'
  ];
  for (const path of paths) {
    const html = pageMarkup(path);
    assert.equal((html.match(/id="scitech-total-views"/g) || []).length, 1, `${path} has one box`);
    assert.match(html, /id="scitech-total-views"[^>]*>3,554\+</, `${path} has the fallback`);
    assert.match(html, /title="3,554 page views counted by Busuanzi until 2026-12-24, plus the visits counted by GoatCounter since then"/, `${path} explains both counts`);
  }
});
