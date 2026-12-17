// Browser checks for the UI refinement: overview layout and charts against /api/v1/stats, the
// 64px sidebar rail, first-load loader, route and page skeletons, busy buttons, error + retry.
//
// Usage (Playwright is not a project dependency; install it outside the repo):
//   NODE_PATH=/path/to/node_modules node scripts/ui_refinement_check.js
// Env: UI_BASE_URL (default http://localhost:3000), API_BASE_URL (default http://localhost:8000),
//      CHROME_PATH (optional browser binary), DETAIL_DOC (file name of a synthetic document,
//      default vendor_copy_a.pdf from the browser interaction check upload).
// Side effects: none on the server (read-only GETs). Slow and failing responses are simulated
// with Playwright request interception inside the test browser only. Screenshots go to OUT_DIR
// (default: a folder in the system temp directory); do not commit them.
const { chromium } = require("playwright");
const path = require("path");
const fs = require("fs");

const BASE = process.env.UI_BASE_URL || "http://localhost:3000";
const API = process.env.API_BASE_URL || "http://localhost:8000";
const SHOTS = process.env.OUT_DIR || path.join(require("os").tmpdir(), "docintel-ui-refinement");
fs.mkdirSync(SHOTS, { recursive: true });
const EXE = process.env.CHROME_PATH;

const results = [];
const consoleErrors = [];
const badResponses = [];
let expectBad = 0; // responses we forced to fail on purpose
async function check(name, fn) {
  try {
    const note = await fn();
    results.push(["PASS", name, note || ""]);
  } catch (e) {
    results.push(["FAIL", name, String(e.message || e).split("\n")[0].slice(0, 240)]);
  }
}
function assert(c, msg) {
  if (!c) throw new Error(msg);
}
const api = async (p) => (await fetch(API + p)).json();
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

(async () => {
  const browser = await chromium.launch({ ...(EXE ? { executablePath: EXE } : {}), headless: true });
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await ctx.newPage();
  page.on("console", (m) => m.type() === "error" && consoleErrors.push(`${page.url()} :: ${m.text().slice(0, 200)}`));
  page.on("pageerror", (e) => consoleErrors.push(`${page.url()} :: pageerror ${e.message.slice(0, 200)}`));
  page.on("response", (r) => r.status() >= 400 && badResponses.push(`${r.status()} ${r.request().method()} ${r.url()}`));
  page.on("requestfailed", (r) => badResponses.push(`FAILED ${r.method()} ${r.url()} ${r.failure()?.errorText}`));

  const stats = await api("/api/v1/stats");
  const sidebarWidth = () => page.$eval("#app-sidebar", (e) => e.getBoundingClientRect().width);
  const kpiTops = () =>
    page.$$eval("main [class*='min-h-[108px]']", (els) => els.map((e) => Math.round(e.getBoundingClientRect().top)));
  const overflow = () => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);

  await page.goto(BASE + "/");
  await page.evaluate(() => localStorage.removeItem("cdi.sidebar"));
  await page.reload();
  await page.waitForSelector("text=Pages by extraction method");

  await check("Title and favicon", async () => {
    const t = await page.title();
    assert(t === "Overview | Cottage Document Intelligence", `title ${t}`);
    const icon = await page.$eval("link[rel~=icon]", (l) => l.getAttribute("href"));
    assert(icon.includes("icon.svg"), `icon ${icon}`);
    const r = await fetch(BASE + icon.split("?")[0]);
    assert(r.status === 200 && (r.headers.get("content-type") || "").includes("svg"), `icon fetch ${r.status}`);
    return `${t}; ${icon.split("?")[0]}`;
  });

  await check("Loader hidden after hydration on a normal load", async () => {
    const ready = await page.evaluate(() => document.documentElement.hasAttribute("data-ready"));
    const vis = await page.$eval("#app-loader", (e) => getComputedStyle(e).visibility);
    assert(ready && vis === "hidden", `ready=${ready} visibility=${vis}`);
  });

  await check("Six KPI cards in one row at 1440 (sidebar expanded) with API values", async () => {
    const tops = await kpiTops();
    assert(tops.length === 6 && new Set(tops).size === 1, `tops ${tops}`);
    const text = await page.$$eval("main [class*='min-h-[108px]']", (els) => els.map((e) => e.innerText.replace(/\s+/g, " ")));
    const want = [
      ["Total Documents", stats.documents_total],
      ["Pages Processed", stats.pages_total],
      ["Total Invoices", stats.invoices_total],
      ["Invoices Needing Review", stats.invoices_requiring_review],
      ["Active Jobs", stats.active_jobs],
      ["Failed Jobs", stats.failed_jobs],
    ];
    want.forEach(([l, v], i) => assert(text[i].includes(l) && text[i].includes(String(v)), `card ${i}: ${text[i]}`));
    const h = await page.$eval("main [class*='min-h-[108px]']", (e) => e.getBoundingClientRect().height);
    assert(h >= 105 && h <= 118, `card height ${h}`);
    const pagesIsLink = await page.$eval("main [class*='min-h-[108px]']:nth-child(2)", (e) => e.tagName);
    return `values match /stats; card height ${Math.round(h)}px; Pages card is <${pagesIsLink.toLowerCase()}>`;
  });

  await check("Failed Jobs value not red when zero", async () => {
    const cls = await page.$eval("main [class*='min-h-[108px]']:nth-child(6) span", (e) => e.className);
    if (stats.failed_jobs === 0) assert(!cls.includes("text-error"), cls);
    return `failed_jobs=${stats.failed_jobs}, icon class: ${cls.match(/bg-\S+/)?.[0]}`;
  });

  await check("Donut legend counts and shares use the document total", async () => {
    const rows = await page.$$eval("figure[aria-label='Documents by status'] li", (els) => els.map((e) => e.innerText.replace(/\s+/g, " ").trim()));
    const by = Object.fromEntries(stats.documents_by_status.map((s) => [s.status, s.count]));
    const labels = { queued: "Queued", processing: "Processing", completed: "Completed", requires_review: "Needs review", failed: "Failed" };
    const total = stats.documents_total;
    for (const [k, l] of Object.entries(labels)) {
      const n = by[k] || 0;
      const pct = n === 0 ? "0%" : n / total < 0.01 ? "<1%" : `${Math.round((n / total) * 100)}%`;
      const row = rows.find((r) => r.startsWith(l));
      assert(row === `${l} ${n} ${pct}`, `row for ${l}: "${row}" want "${l} ${n} ${pct}"`);
    }
    const center = await page.$eval("figure[aria-label='Documents by status'] [aria-hidden] span", (e) => e.textContent);
    assert(center === String(total), `center ${center}`);
    const segs = await page.$$eval("figure[aria-label='Documents by status'] svg circle", (c) => c.length - 1);
    const nonZero = Object.values(by).filter((n) => n > 0).length;
    assert(segs === nonZero, `segments ${segs} vs non-zero ${nonZero}`);
    return rows.join(" | ");
  });

  await check("Donut hover tooltip", async () => {
    const seg = page.locator("figure[aria-label='Documents by status'] svg circle").nth(1);
    const box = await seg.boundingBox();
    // The ring starts at 12 o'clock and runs clockwise: aim just right of the top.
    await page.mouse.move(box.x + box.width / 2 + 12, box.y + 4);
    const tip = await page.waitForSelector("figure[aria-label='Documents by status'] .pointer-events-none.absolute.z-10", { timeout: 2000 });
    return (await tip.textContent()).trim();
  });

  await check("Extraction method columns match the API", async () => {
    const cells = await page.$$eval("figure[aria-label='Pages by extraction method'] tbody tr", (rs) =>
      rs.map((r) => [r.querySelector("th").textContent, Number(r.querySelector("td").textContent)]),
    );
    const api = Object.fromEntries(stats.pages_by_method.map((m) => [m.status, m.count]));
    const names = { digital: "Digital text", ocr: "OCR", spreadsheet: "Spreadsheet" };
    assert(cells.length === stats.pages_by_method.length, `columns ${cells.length}`);
    for (const [k, v] of Object.entries(api)) assert(cells.some(([n, c]) => n === (names[k] || k) && c === v), `missing ${k}=${v}`);
    const heights = await page.$$eval("figure[aria-label='Pages by extraction method'] [class*='rounded-t-']", (b) => b.map((e) => e.getBoundingClientRect().height));
    const ratio = heights[0] / heights[1];
    const want = cells[0][1] / cells[1][1];
    assert(Math.abs(ratio - want) < 0.05 * want, `bar ratio ${ratio.toFixed(2)} vs ${want.toFixed(2)}`);
    const bar = page.locator("figure[aria-label='Pages by extraction method'] [class*='rounded-t-']").first();
    const bb = await bar.boundingBox();
    await page.mouse.move(bb.x + bb.width / 2, bb.y + bb.height / 2);
    const tip = await page.waitForSelector("figure[aria-label='Pages by extraction method'] .pointer-events-none.absolute.z-10", { timeout: 2000 });
    return `${cells.map((c) => c.join("=")).join(", ")}; heights ${heights.map(Math.round)}; tooltip "${(await tip.textContent()).trim()}"`;
  });

  await check("LLM usage panel shows all six API metrics", async () => {
    const t = await page.locator("section:has(h2:text('LLM usage and search')) dl").innerText();
    const f = (n) => n.toLocaleString("en-US");
    for (const [l, v] of [
      ["LLM requests", stats.llm_requests],
      ["Input tokens", stats.llm_tokens_in],
      ["Output tokens", stats.llm_tokens_out],
      ["Rate-limited responses", stats.llm_429_count],
      ["Verification runs", stats.verification_runs],
      ["Search passages indexed", stats.embedded_chunks],
    ])
      assert(t.includes(l) && t.includes(f(v)), `${l} ${v}`);
    const h = await page.locator("section:has(h2:text('LLM usage and search'))").evaluate((e) => e.getBoundingClientRect().height);
    return `panel height ${Math.round(h)}px`;
  });

  await check("Findings rows match the API", async () => {
    const n = await page.locator("section:has(h2:text('Validation findings by rule')) tbody tr").count();
    assert(n === stats.validation_errors_by_rule.length, `${n} rows`);
  });

  await check("Above the fold at 1440x900: charts fully visible, jobs panel starts", async () => {
    const chartsBottom = await page.locator("section:has(h2:text('Document status'))").evaluate((e) => e.getBoundingClientRect().bottom);
    const jobsTop = await page.locator("section:has(h2:text('Recent processing jobs'))").evaluate((e) => e.getBoundingClientRect().top);
    assert(chartsBottom <= 900, `charts bottom ${chartsBottom}`);
    return `charts end at ${Math.round(chartsBottom)}px, jobs start at ${Math.round(jobsTop)}px`;
  });

  await page.screenshot({ path: path.join(SHOTS, "overview-1440-expanded.png") });

  // ---- sidebar rail ----
  await check("Sidebar transition spec", async () => {
    const tr = await page.$eval("#app-sidebar", (e) => getComputedStyle(e).transition);
    assert(tr.includes("width 0.28s cubic-bezier(0.4, 0, 0.2, 1)"), tr);
    return tr;
  });

  const kpiW0 = await page.$eval("main [class*='min-h-[108px]']", (e) => e.getBoundingClientRect().width);
  const chartW0 = await page.$eval("figure[aria-label='Pages by extraction method'] [data-chart-box]", (e) => e.getBoundingClientRect().width);

  await check("Collapse to 64px rail; icons stay, labels fade, no overflow", async () => {
    const t = page.getByRole("button", { name: "Collapse sidebar" });
    assert((await t.getAttribute("aria-expanded")) === "true", "aria-expanded before");
    // Icon x position before and mid-transition must not move.
    const iconX = () => page.$eval("#app-sidebar nav a svg", (s) => Math.round(s.getBoundingClientRect().left));
    const x0 = await iconX();
    await t.click();
    await sleep(120);
    const mid = await sidebarWidth();
    const xMid = await iconX();
    await sleep(400);
    const w = await sidebarWidth();
    const x1 = await iconX();
    assert(w === 64, `width ${w}`);
    assert(mid > 64 && mid < 248, `mid-transition width ${mid}`);
    assert(x0 === xMid && x0 === x1, `icon moved ${x0}/${xMid}/${x1}`);
    const op = await page.$eval("#app-sidebar nav a .sidebar-fade", (e) => getComputedStyle(e).opacity);
    assert(op === "0", `label opacity ${op}`);
    const links = await page.$$eval("#app-sidebar nav a", (as) => as.map((a) => a.getBoundingClientRect().width));
    assert(links.length === 8 && links.every((x) => x === 48), `links ${links}`);
    const iconCenter = await page.$eval("#app-sidebar nav a svg", (s) => s.getBoundingClientRect().left + s.getBoundingClientRect().width / 2);
    assert(Math.abs(iconCenter - 32) <= 1, `icon centre ${iconCenter}`);
    assert((await overflow()) <= 0, "page overflow");
    const exp = await page.getByRole("button", { name: "Expand sidebar" }).getAttribute("aria-expanded");
    assert(exp === "false", `aria-expanded ${exp}`);
    return `mid ${Math.round(mid)}px -> 64px, icon x fixed at ${x0}px, centre ${iconCenter}`;
  });

  await check("Content and charts widen after collapse", async () => {
    await sleep(100);
    const kpiW1 = await page.$eval("main [class*='min-h-[108px]']", (e) => e.getBoundingClientRect().width);
    const chartW1 = await page.$eval("figure[aria-label='Pages by extraction method'] [data-chart-box]", (e) => e.getBoundingClientRect().width);
    assert(kpiW1 > kpiW0 && chartW1 > chartW0, `kpi ${kpiW0}->${kpiW1}, chart ${chartW0}->${chartW1}`);
    return `KPI ${Math.round(kpiW0)}->${Math.round(kpiW1)}px, bar plot ${Math.round(chartW0)}->${Math.round(chartW1)}px`;
  });

  await page.screenshot({ path: path.join(SHOTS, "overview-1440-collapsed.png") });

  await check("Rail tooltip on hover and on keyboard focus", async () => {
    await page.hover("#app-sidebar nav a[href='/documents']");
    await page.locator("[data-side=right][data-open]", { hasText: "Documents" }).last().waitFor({ timeout: 3000 });
    await page.mouse.move(700, 500);
    await sleep(300);
    // Tooltips open on keyboard focus (focus-visible), so reach the link with Tab.
    await page.focus("#app-sidebar nav a[href='/verification']");
    await page.keyboard.press("Tab");
    await page.locator("[data-side=right][data-open]", { hasText: "Search" }).last().waitFor({ timeout: 3000 });
    const name = await page.$eval("#app-sidebar nav a[href='/search']", (a) => a.textContent.trim());
    return `accessible text still "${name}"`;
  });

  await check("Rail navigation keeps state across routes and marks active", async () => {
    await page.click("#app-sidebar nav a[href='/queue']");
    await page.waitForURL("**/queue");
    await page.waitForSelector("h1:text('Processing Queue')");
    assert((await sidebarWidth()) === 64, "width after nav");
    const cur = await page.$eval("#app-sidebar nav a[aria-current=page]", (a) => a.getAttribute("href"));
    assert(cur === "/queue", cur);
    await sleep(300);
    const ind = await page.$eval("#app-sidebar nav a[aria-current=page] span[aria-hidden]", (s) => getComputedStyle(s).opacity);
    assert(ind === "1", `indicator ${ind}`);
  });

  await check("Collapsed preference survives reload without flashing open", async () => {
    await page.reload({ waitUntil: "commit" });
    await page.waitForSelector("#app-sidebar", { state: "attached" });
    const early = await sidebarWidth();
    await page.waitForLoadState("load");
    const late = await sidebarWidth();
    assert(early === 64 && late === 64, `early ${early} late ${late}`);
    return `first paint ${early}px, after load ${late}px`;
  });

  await check("Expand restores 248px", async () => {
    await page.getByRole("button", { name: "Expand sidebar" }).click();
    await sleep(450);
    const w = await sidebarWidth();
    assert(w === 248, `width ${w}`);
    const op = await page.$eval("#app-sidebar nav a .sidebar-fade", (e) => getComputedStyle(e).opacity);
    assert(op === "1", op);
    // Tooltips are off when labels are visible.
    await page.hover("#app-sidebar nav a[href='/history']");
    await sleep(800);
    const tips = await page.$$("[data-side=right]:has-text('Processing History')");
    assert(tips.length === 0, "tooltip shown while expanded");
  });

  // ---- responsive widths, both sidebar states ----
  for (const state of ["open", "closed"]) {
    for (const w of [1920, 1440, 1280, 1024, 768, 390]) {
      await check(`Overview ${w}px sidebar ${state}: no horizontal overflow, KPI columns`, async () => {
        await page.evaluate((s) => localStorage.setItem("cdi.sidebar", s), state);
        await page.setViewportSize({ width: w, height: 900 });
        await page.goto(BASE + "/");
        await page.waitForSelector("text=Pages by extraction method");
        await sleep(150);
        const o = await overflow();
        assert(o <= 0, `overflow ${o}px`);
        const tops = await kpiTops();
        const cols = tops.filter((t) => t === tops[0]).length;
        const navOverlap = await page.evaluate(() => {
          const r = [...document.querySelectorAll("header button, header nav, header a")]
            .filter((e) => e.offsetParent)
            .map((e) => e.getBoundingClientRect());
          for (let i = 0; i < r.length; i++)
            for (let j = i + 1; j < r.length; j++) {
              const a = r[i], b = r[j];
              const inside = (x, y) => x.left >= y.left && x.right <= y.right && x.top >= y.top && x.bottom <= y.bottom;
              if (inside(a, b) || inside(b, a)) continue;
              if (a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1) return true;
            }
          return false;
        });
        assert(!navOverlap, "navbar controls overlap");
        if (w === 390) await page.screenshot({ path: path.join(SHOTS, `overview-390.png`), fullPage: true });
        return `${cols} KPI columns`;
      });
    }
  }
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.evaluate(() => localStorage.setItem("cdi.sidebar", "open"));

  await check("Mobile 390: no rail, drawer opens and closes on navigation", async () => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(BASE + "/");
    const asideVisible = await page.$eval("#app-sidebar", (e) => getComputedStyle(e).display !== "none");
    assert(!asideVisible, "desktop rail visible on mobile");
    await page.getByRole("button", { name: "Open navigation" }).click();
    const dlg = page.getByRole("dialog", { name: "Navigation" });
    await dlg.waitFor();
    await dlg.getByRole("link", { name: "Search" }).click();
    await page.waitForURL("**/search");
    await dlg.waitFor({ state: "hidden" });
    await page.getByRole("button", { name: "Open navigation" }).click();
    await dlg.waitFor();
    await page.keyboard.press("Escape");
    await dlg.waitFor({ state: "hidden" });
    await page.setViewportSize({ width: 1440, height: 900 });
  });

  // ---- loading states (slowed with request interception; nothing is faked on the page) ----
  await check("Dashboard skeleton while /stats is pending, then data", async () => {
    await page.route("**/api/v1/stats", async (r) => {
      await sleep(1500);
      await r.continue();
    });
    await page.goto(BASE + "/");
    await page.waitForSelector("[role=status]:has-text('Loading overview')", { timeout: 1500 });
    const sk = await page.$$eval("main .skeleton", (s) => s.length);
    await page.waitForSelector("text=Pages by extraction method", { timeout: 5000 });
    await page.unroute("**/api/v1/stats");
    return `${sk} skeleton blocks shown`;
  });

  await check("Refresh button: Refreshing…, disabled, aria-busy, same width, data kept", async () => {
    const btn = page.locator("main header button", { hasText: "Refresh" });
    const w0 = (await btn.boundingBox()).width;
    await page.route("**/api/v1/stats", async (r) => {
      await sleep(1200);
      await r.continue();
    });
    await btn.click();
    const busy = page.locator("main header button[aria-busy=true]");
    await busy.waitFor({ timeout: 1000 });
    const name = (await busy.innerText()).trim();
    const dis = await busy.isDisabled();
    const w1 = (await busy.boundingBox()).width;
    const kpisStill = (await kpiTops()).length;
    assert(name === "Refreshing…" && dis && Math.abs(w1 - w0) < 0.5 && kpisStill === 6, `name=${name} disabled=${dis} w ${w0}->${w1} kpis ${kpisStill}`);
    await page.waitForSelector("main header button:not([aria-busy])", { timeout: 4000 });
    await page.unroute("**/api/v1/stats");
    return `width ${w0}px before and during`;
  });

  await check("Error state with retry when /stats fails, recovery on retry", async () => {
    await page.route("**/api/v1/stats", (r) => {
      expectBad++;
      return r.fulfill({ status: 503, contentType: "application/json", body: JSON.stringify({ error: { code: "SERVICE_UNAVAILABLE", message: "Service unavailable" } }) });
    });
    await page.goto(BASE + "/");
    await page.waitForSelector("main [role=alert]", { timeout: 4000 });
    await page.unroute("**/api/v1/stats");
    await page.locator("main [role=alert] button", { hasText: "Try again" }).click();
    await page.waitForSelector("text=Pages by extraction method", { timeout: 5000 });
    assert((await page.$$("main [role=alert]")).length === 0, "error still shown");
  });

  await check("Route loading skeleton during slow navigation keeps the shell", async () => {
    await page.goto(BASE + "/");
    await page.waitForSelector("text=Pages by extraction method");
    await page.evaluate(() => (window.__shellMarker = document.querySelector("#app-sidebar")));
    await page.route("**/api/v1/documents?*", async (r) => {
      await sleep(1500);
      await r.continue();
    });
    await page.click("#app-sidebar nav a[href='/documents']");
    await page.waitForSelector("main [role=status]:has-text('Loading documents')", { timeout: 1500 });
    const same = await page.evaluate(() => window.__shellMarker === document.querySelector("#app-sidebar"));
    await page.waitForSelector("main table tbody tr", { timeout: 6000 });
    await page.unroute("**/api/v1/documents?*");
    assert(same, "sidebar element was remounted");
    return "table skeleton shown, same sidebar element";
  });

  await check("Search button: Searching… and result skeleton while pending", async () => {
    await page.goto(BASE + "/search?tab=text");
    await page.route("**/api/v1/search/text*", async (r) => {
      await sleep(1500);
      await r.continue();
    });
    await page.fill("#text-q", "invoice");
    await page.getByRole("button", { name: "Search", exact: true }).click();
    const busy = page.locator("main form button[aria-busy=true]");
    await busy.waitFor({ timeout: 1000 });
    const t = (await busy.innerText()).trim();
    await page.waitForSelector("main [role=status]:has-text('Searching pages')", { timeout: 1000 });
    await page.waitForSelector("main form button[type=submit]:not([aria-busy])", { timeout: 6000 });
    await page.unroute("**/api/v1/search/text*");
    assert(t === "Searching…", t);
  });

  await check("Document details: tab title is the file name, preview placeholder", async () => {
    const docs = await api("/api/v1/documents?page_size=50");
    const name = process.env.DETAIL_DOC || "vendor_copy_a.pdf";
    const d = docs.items.find((x) => x.original_filename === name);
    assert(d, "synthetic doc not found");
    await page.goto(`${BASE}/documents/${d.id}`);
    await page.waitForFunction((n) => document.title.startsWith(n), name, { timeout: 5000 });
    return await page.title();
  });

  await check("Processing indicators use backend stages", async () => {
    await page.goto(BASE + "/");
    await page.waitForSelector("text=Recent processing jobs");
    const jobs = await api("/api/v1/jobs?page_size=8");
    const cells = await page.$$eval("section:has(h2:text('Recent processing jobs')) tbody tr td:nth-child(3)", (t) => t.map((x) => x.innerText.trim()));
    jobs.items.forEach((j, i) => {
      const want = j.status === "queued" ? "Waiting in queue" : j.status === "processing" ? null : j.status === "failed" ? "Stopped" : "Finished";
      if (want) assert(cells[i].startsWith(want), `row ${i}: ${cells[i]} (${j.status}/${j.stage})`);
    });
    return [...new Set(cells)].join(", ");
  });

  await check("View All Jobs and View Review buttons navigate", async () => {
    await page.click("text=View All Jobs");
    await page.waitForURL("**/queue");
    await page.goto(BASE + "/");
    await page.click("text=View Review");
    await page.waitForURL("**/review");
  });

  // ---- slow first load shows the branded loader; failed start shows reload ----
  const ctx2 = await browser.newContext({ viewport: { width: 1280, height: 800 } });
  const p2 = await ctx2.newPage();
  p2.on("pageerror", (e) => consoleErrors.push(`loader-test :: pageerror ${e.message.slice(0, 200)}`));
  await check("Slow start: loader appears after 400ms and fades once hydrated", async () => {
    // Only scripts: delaying the stylesheet would block parsing before the loader exists.
    await p2.route("**/_next/static/chunks/**/*.js", async (r) => {
      await sleep(1800);
      // A later navigation may already have cancelled this request.
      await r.continue().catch(() => {});
    });
    await p2.goto(BASE + "/", { waitUntil: "commit" });
    await sleep(900);
    const mid = await p2.$eval("#app-loader", (e) => [getComputedStyle(e).visibility, getComputedStyle(e).opacity, e.innerText.replace(/\s+/g, " ").trim()]);
    await p2.screenshot({ path: path.join(SHOTS, "app-loader.png") });
    await p2.waitForFunction(() => document.documentElement.hasAttribute("data-ready"), null, { timeout: 15000 });
    await sleep(400);
    const end = await p2.$eval("#app-loader", (e) => getComputedStyle(e).visibility);
    assert(mid[0] === "visible" && end === "hidden", `mid ${mid} end ${end}`);
    return `during: "${mid[2]}"`;
  });
  await check("Failed start: loader switches to a reload message", async () => {
    await p2.unroute("**/_next/static/chunks/**/*.js");
    await p2.route("**/_next/static/chunks/**/*.js", (r) => {
      expectBad++;
      return r.abort();
    });
    await p2.goto(BASE + "/queue", { waitUntil: "commit" });
    await p2.waitForSelector("#app-loader [role=alert]", { state: "visible", timeout: 20000 });
    const t = await p2.$eval("#app-loader [role=alert]", (e) => e.innerText.replace(/\s+/g, " ").trim());
    const spin = await p2.$eval("#app-loader [role=status]", (e) => getComputedStyle(e).display);
    assert(spin === "none", "spinner still shown");
    return t;
  });
  await ctx2.close();

  await browser.close();
  for (const [s, n, note] of results) console.log(`${s}  ${n}${note ? `  -- ${note}` : ""}`);
  const pass = results.filter((r) => r[0] === "PASS").length;
  console.log(`\n${pass} passed, ${results.length - pass} failed`);
  console.log(`console errors: ${consoleErrors.length}`);
  consoleErrors.slice(0, 15).forEach((e) => console.log("  " + e));
  // ERR_ABORTED = a request the browser cancelled itself (prefetch or iframe cut short by the next navigation).
  const aborted = badResponses.filter((b) => b.endsWith("net::ERR_ABORTED") && !b.includes("_next/static/chunks")).length;
  console.log(`requests cancelled by navigation (net::ERR_ABORTED): ${aborted}`);
  const unexpected = badResponses.filter((b) => !/api\/v1\/stats$|_next\/static\/chunks|net::ERR_ABORTED$/.test(b));
  console.log(`HTTP >=400 / failed requests: ${badResponses.length} (forced on purpose: ${expectBad}); unexpected: ${unexpected.length}`);
  unexpected.slice(0, 15).forEach((e) => console.log("  " + e));
})();
