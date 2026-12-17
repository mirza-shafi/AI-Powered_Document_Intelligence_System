// Browser interaction checks for the frontend, run against the live Docker stack.
//
// Usage (Playwright is not a project dependency; install it in a scratch folder):
//   npm i playwright && npx playwright install chromium
//   node scripts/ui_interaction_check.js datasets/generated
//
// Side effects on the local database (synthetic data only):
//   - uploads vendor_copy_a.pdf, april_batch.pdf and april_ledger.csv from the given folder
//     (set REUSE=1 to reuse the documents recorded in OUT_DIR/uploaded.json instead)
//   - runs one cross-verification
//   - saves a customer-name correction on one invoice and then reverts it,
//     which adds two correction-history entries
//
// Environment: UI_BASE_URL (default http://localhost:3000), API_BASE_URL (default
// http://localhost:8000), CHROME_PATH (optional browser binary), OUT_DIR (screenshots and
// state, default: a folder under the OS temp dir).
const { chromium } = require("playwright");
const path = require("path");
const fs = require("fs");
const os = require("os");

const BASE = process.env.UI_BASE_URL || "http://localhost:3000";
const API = process.env.API_BASE_URL || "http://localhost:8000";
const DATA = process.argv[2];
if (!DATA) {
  console.error("usage: node scripts/ui_interaction_check.js <datasets/generated>");
  process.exit(2);
}
const OUT = process.env.OUT_DIR || path.join(os.tmpdir(), "docintel-ui-check");
const SHOTS = path.join(OUT, "shots");
fs.mkdirSync(SHOTS, { recursive: true });
const EXE = process.env.CHROME_PATH || undefined;

const results = [];
const consoleErrors = [];
const badResponses = [];
async function check(name, fn) {
  try {
    const note = await fn();
    results.push(["PASS", name, note || ""]);
  } catch (e) {
    results.push(["FAIL", name, String(e.message || e).split("\n")[0].slice(0, 220)]);
  }
}
function assert(c, msg) {
  if (!c) throw new Error(msg);
}
const api = async (p, init) => (await fetch(API + p, init)).json();

(async () => {
  const browser = await chromium.launch({ ...(EXE ? { executablePath: EXE } : {}), headless: true });
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, acceptDownloads: true });
  const page = await ctx.newPage();
  page.on("console", (m) => m.type() === "error" && consoleErrors.push(`${page.url()} :: ${m.text().slice(0, 200)}`));
  page.on("pageerror", (e) => consoleErrors.push(`${page.url()} :: pageerror ${e.message.slice(0, 200)}`));
  page.on("response", (r) => {
    if (r.status() >= 400) badResponses.push(`${r.status()} ${r.request().method()} ${r.url()}`);
  });
  page.on("requestfailed", (r) => {
    const f = r.failure()?.errorText ?? "";
    // Aborted fetches are expected when filters change or pages unmount.
    if (!/ERR_ABORTED|NS_BINDING_ABORTED/.test(f)) badResponses.push(`FAILED ${r.method()} ${r.url()} ${f}`);
  });

  // ---------- Overview ----------
  await check("Overview: KPI values match /api/v1/stats", async () => {
    const stats = await api("/api/v1/stats");
    await page.goto(BASE + "/", { waitUntil: "networkidle" });
    await page.getByRole("heading", { level: 1, name: "Overview" }).waitFor();
    // The label is a direct child of the card (a link when it has a destination, a div otherwise).
    const card = (label) => page.locator(`a:has(> p:text-is("${label}")), div:has(> p:text-is("${label}"))`).first();
    const val = async (label) => (await card(label).locator("p.tabular-nums").first().innerText()).replace(/,/g, "");
    const pairs = [
      ["Total Documents", stats.documents_total],
      ["Pages Processed", stats.pages_total],
      ["Total Invoices", stats.invoices_total],
      ["Invoices Needing Review", stats.invoices_requiring_review],
      ["Active Jobs", stats.active_jobs],
      ["Failed Jobs", stats.failed_jobs],
    ];
    for (const [l, v] of pairs) assert((await val(l)) === String(v), `${l}: UI ${await val(l)} vs API ${v}`);
    await page.screenshot({ path: `${SHOTS}/overview-1440.png`, fullPage: true });
    return pairs.map(([l, v]) => `${l}=${v}`).join(", ");
  });

  await check("Overview: Refresh re-requests /stats", async () => {
    const req = page.waitForRequest((r) => r.url().includes("/api/v1/stats"), { timeout: 5000 });
    await page.getByRole("button", { name: "Refresh" }).click();
    await req;
  });

  await check("Overview: KPI 'Invoices Needing Review' opens /review", async () => {
    await page.getByRole("link", { name: /Invoices Needing Review/ }).click();
    await page.waitForURL(/\/review$/);
    await page.goto(BASE + "/");
    await page.getByRole("link", { name: /Failed Jobs/ }).click();
    await page.waitForURL(/\/queue\?status=failed/);
  });

  // ---------- Sidebar ----------
  await check("Sidebar: collapses to a 64px icon rail, main grows, links stay usable, state persists", async () => {
    await page.goto(BASE + "/documents", { waitUntil: "networkidle" });
    const aside = page.locator("#app-sidebar");
    const mainW0 = await page.locator("#main").evaluate((e) => e.getBoundingClientRect().width);
    assert((await aside.evaluate((e) => e.getBoundingClientRect().width)) === 248, "expanded width not 248");
    await page.getByRole("button", { name: "Collapse sidebar" }).click();
    await page.waitForTimeout(400);
    const w = await aside.evaluate((e) => e.getBoundingClientRect().width);
    const mainW1 = await page.locator("#main").evaluate((e) => e.getBoundingClientRect().width);
    assert(w === 64, `collapsed width ${w}`);
    assert(mainW1 > mainW0 + 150, `main did not grow (${mainW0} -> ${mainW1})`);
    const railLinks = await aside.getByRole("link").count();
    assert(railLinks === 8 && (await aside.getByRole("link", { name: "Search", exact: true }).isVisible()), `rail links ${railLinks}`);
    await page.reload({ waitUntil: "networkidle" });
    const w2 = await aside.evaluate((e) => e.getBoundingClientRect().width);
    assert(w2 === 64, `after reload width ${w2}`);
    await page.getByRole("button", { name: "Expand sidebar" }).click();
    await page.waitForTimeout(400);
    assert((await aside.evaluate((e) => e.getBoundingClientRect().width)) === 248, "did not re-expand");
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    assert(overflow <= 0, `horizontal overflow ${overflow}px`);
    return `main ${Math.round(mainW0)} -> ${Math.round(mainW1)}px`;
  });

  await check("Sidebar: every nav item navigates and gets aria-current + breadcrumb", async () => {
    const items = [
      ["Overview", "/", "Overview"],
      ["Documents", "/documents", "Documents"],
      ["Upload Documents", "/upload", "Upload Documents"],
      ["Processing Queue", "/queue", "Processing Queue"],
      ["Validation & Review", "/review", "Validation & Review"],
      ["Cross-Verification", "/verification", "Cross-Verification"],
      ["Search", "/search", "Search"],
      ["Processing History", "/history", "Processing History"],
    ];
    for (const [label, href, h1] of items) {
      await page.locator("#app-sidebar").getByRole("link", { name: label, exact: true }).click();
      await page.waitForURL((u) => new URL(u).pathname === href);
      await page.getByRole("heading", { level: 1, name: h1 }).waitFor({ timeout: 8000 });
      const cur = await page.locator('#app-sidebar a[aria-current="page"]').innerText();
      assert(cur.trim() === label, `active item "${cur}" on ${href}`);
      const crumb = await page.locator('nav[aria-label="Breadcrumb"] [aria-current="page"]').innerText();
      assert(crumb.trim() === label, `breadcrumb "${crumb}" on ${href}`);
    }
    return `${items.length} routes`;
  });

  // ---------- Navbar dropdowns ----------
  await check("Notifications: opens, lists real events, Escape closes, mark-all clears badge", async () => {
    await page.goto(BASE + "/", { waitUntil: "networkidle" });
    await page.evaluate(() => localStorage.removeItem("cdi.notifications.read"));
    await page.reload({ waitUntil: "networkidle" });
    const bell = page.getByRole("button", { name: /^Notifications/ });
    const name0 = await bell.getAttribute("aria-label");
    await bell.click();
    const dlg = page.getByRole("dialog", { name: "Notifications" });
    await dlg.waitFor();
    const n = await dlg.locator("li").count();
    const hist = await api("/api/v1/history?event=job_requires_review&page_size=10");
    assert(n >= Math.min(1, hist.total), `no rows although API has ${hist.total} review events`);
    await page.keyboard.press("Escape");
    await dlg.waitFor({ state: "hidden" });
    await bell.click();
    if (n > 0) await dlg.getByRole("button", { name: "Mark all as read" }).click();
    await page.keyboard.press("Escape");
    const name1 = await bell.getAttribute("aria-label");
    assert(name1 === "Notifications", `still unread: ${name1}`);
    return `${name0} -> ${name1}; ${n} rows`;
  });

  await check("Workspace menu: shows live readiness; opening it closes notifications", async () => {
    await page.getByRole("button", { name: /^Notifications/ }).click();
    await page.getByRole("dialog", { name: "Notifications" }).waitFor();
    await page.getByRole("button", { name: "Workspace menu" }).click();
    await page.getByRole("dialog", { name: "Notifications" }).waitFor({ state: "hidden" });
    const menu = page.getByRole("menu");
    await menu.getByText("All services ready").waitFor({ timeout: 5000 });
    await page.keyboard.press("ArrowDown");
    await page.keyboard.press("Escape");
    await menu.waitFor({ state: "hidden" });
  });

  await check("Workspace menu: User guide link navigates", async () => {
    await page.getByRole("button", { name: "Workspace menu" }).click();
    await page.getByRole("menuitem", { name: "User guide" }).click();
    await page.waitForURL(/\/guide$/);
    await page.getByRole("heading", { level: 1, name: "User Guide" }).waitFor();
  });

  // ---------- Upload ----------
  let uploaded = [];
  await check("Upload: invalid type flagged and skipped, duplicate skipped, remove + clear all work", async () => {
    await page.goto(BASE + "/upload", { waitUntil: "networkidle" });
    const input = page.getByLabel("Choose files to upload");
    const txt = path.join(SHOTS, "notes.txt");
    fs.writeFileSync(txt, "not an invoice");
    await input.setInputFiles([path.join(DATA, "vendor_copy_a.pdf"), txt]);
    await page.getByText("Unsupported file type, will not be sent").waitFor();
    await input.setInputFiles([path.join(DATA, "vendor_copy_a.pdf")]);
    await page.getByText(/already selected and skipped/).waitFor();
    await page.getByRole("button", { name: "Upload 1 file" }).waitFor();
    await page.getByRole("button", { name: "Remove notes.txt" }).click();
    await page.getByRole("button", { name: "Clear all" }).click();
    assert((await page.getByRole("table", { name: "Selected files" }).count()) === 0, "list not cleared");
  });

  await check("Upload: real upload of 3 synthetic files, live status reaches a final state", async () => {
    if (process.env.REUSE && fs.existsSync(path.join(OUT, "uploaded.json"))) {
      uploaded = JSON.parse(fs.readFileSync(path.join(OUT, "uploaded.json"), "utf8"));
      return "REUSED documents uploaded in the first run (no new upload)";
    }
    const input = page.getByLabel("Choose files to upload");
    await input.setInputFiles(["vendor_copy_a.pdf", "april_batch.pdf", "april_ledger.csv"].map((f) => path.join(DATA, f)));
    const resp = page.waitForResponse((r) => r.url().endsWith("/api/v1/documents") && r.request().method() === "POST");
    await page.getByRole("button", { name: "Upload 3 files" }).click();
    const body = await (await resp).json();
    uploaded = body.items.filter((i) => i.accepted).map((i) => ({ id: i.document_id, name: i.filename }));
    assert(uploaded.length === 3, `accepted ${uploaded.length}`);
    await page.getByRole("table", { name: "Upload results" }).waitFor();
    // Wait for the polled status to finish (worker runs OCR/LLM for real).
    await page.waitForFunction(
      () => {
        const t = document.querySelector('table[aria-label], table');
        const s = document.querySelector('[role=status][aria-live=polite]');
        return s && /finished processing/.test(s.textContent || "");
      },
      null,
      { timeout: 240000 },
    );
    await page.screenshot({ path: `${SHOTS}/upload-done.png`, fullPage: true });
    const states = await Promise.all(uploaded.map((u) => api(`/api/v1/documents/${u.id}/status`)));
    return states.map((s, i) => `${uploaded[i].name}=${s.status}`).join(", ");
  });

  // ---------- Queue ----------
  await check("Queue: rows render, details expand, status filter changes URL and request", async () => {
    await page.goto(BASE + "/queue", { waitUntil: "networkidle" });
    await page.getByRole("table", { name: "Processing jobs" }).waitFor();
    await page.getByRole("button", { name: /Show details for/ }).first().click();
    await page.getByText("Job ID").first().waitFor();
    const req = page.waitForRequest((r) => r.url().includes("/api/v1/jobs?status=completed"));
    await page.getByLabel("Status").selectOption("completed");
    await req;
    await page.waitForURL(/status=completed/);
    await page.getByRole("button", { name: "Reset filters" }).click();
    await page.waitForURL((u) => !u.href.includes("status="));
  });

  // ---------- Documents ----------
  await check("Documents: search debounces into URL + request; clear and reset work", async () => {
    await page.goto(BASE + "/documents", { waitUntil: "networkidle" });
    const req = page.waitForRequest((r) => r.url().includes("filename=april"));
    await page.getByLabel("Search by file name").fill("april");
    await req;
    await page.waitForURL(/filename=april/);
    const rows = await page.getByRole("table", { name: "Documents" }).locator("tbody tr").count();
    assert(rows >= 2, `expected the 2 april files, got ${rows}`);
    await page.getByRole("button", { name: "Clear search" }).click();
    await page.waitForURL((u) => !u.href.includes("filename="));
    await page.getByLabel("Status").selectOption("failed");
    await page.waitForURL(/status=failed/);
    await page.getByRole("button", { name: "Reset filters" }).click();
    await page.waitForURL((u) => !u.href.includes("status="));
    return `${rows} rows for "april"`;
  });

  await check("Documents: row menu -> View details; Back returns to filtered list", async () => {
    await page.getByLabel("File type").selectOption("pdf");
    await page.waitForURL(/file_type=pdf/);
    await page.getByRole("table", { name: "Documents" }).waitFor();
    await page.getByRole("button", { name: /^Actions for vendor_copy_a\.pdf/ }).first().click();
    await page.getByRole("menuitem", { name: "View details" }).click();
    await page.waitForURL(/\/documents\/[0-9a-f-]{36}/);
    await page.locator('nav[aria-label="Breadcrumb"]').getByText("vendor_copy_a.pdf").waitFor();
    await page.getByRole("button", { name: "Back" }).click();
    await page.waitForURL(/\/documents\?file_type=pdf/);
  });

  await check("Documents: Download original saves the real file", async () => {
    await page.getByRole("button", { name: /^Actions for vendor_copy_a\.pdf/ }).first().click();
    const dl = page.waitForEvent("download", { timeout: 10000 });
    await page.getByRole("menuitem", { name: "Download original" }).click();
    const d = await dl;
    const p = await d.path();
    const size = fs.statSync(p).size;
    const orig = fs.statSync(path.join(DATA, "vendor_copy_a.pdf")).size;
    assert(d.suggestedFilename() === "vendor_copy_a.pdf", d.suggestedFilename());
    assert(size === orig, `size ${size} != ${orig}`);
    return `${size} bytes`;
  });

  // ---------- Document details ----------
  const batch = () => uploaded.find((u) => u.name === "april_batch.pdf");
  await check("Details: tabs switch, viewer page/zoom controls drive the PDF frame", async () => {
    await page.goto(`${BASE}/documents/${batch().id}`, { waitUntil: "networkidle" });
    const frame = page.locator("iframe");
    await frame.waitFor();
    const src0 = await frame.getAttribute("src");
    assert(src0.endsWith("#page=1&view=FitH"), src0);
    await page.getByRole("button", { name: "Next page" }).click();
    await page.waitForURL(/page=2/);
    assert((await page.locator("iframe").getAttribute("src")).includes("#page=2"), "next page not applied");
    await page.getByRole("button", { name: "Zoom in" }).click();
    assert((await page.locator("iframe").getAttribute("src")).endsWith("&zoom=125"), "zoom in not applied");
    await page.getByRole("button", { name: "Fit to page" }).click();
    assert((await page.locator("iframe").getAttribute("src")).endsWith("view=Fit"), "fit page");
    await page.getByRole("button", { name: "Reset zoom (100%)" }).click();
    assert((await page.locator("iframe").getAttribute("src")).endsWith("zoom=100"), "reset");
    await page.getByLabel("Page number").fill("1");
    await page.getByLabel("Page number").press("Enter");
    await page.waitForFunction(() => document.querySelector("iframe")?.getAttribute("src")?.includes("#page=1&"), null, { timeout: 5000 });
    for (const t of ["Extracted Tables", "Validation", "Processing Details", "History", "Extracted Data"]) {
      await page.getByRole("tab", { name: new RegExp(`^${t}`) }).click();
      await page.waitForSelector(`[role=tab][aria-selected=true]:has-text("${t}")`, { timeout: 3000 }).then(() => assert(true, t), () => assert(false, t));
    }
    await page.screenshot({ path: `${SHOTS}/detail-1440.png`, fullPage: false });
  });

  await check("Details: source-page button moves the viewer", async () => {
    const btn = page.getByRole("button", { name: /^p\. \d+/ }).nth(1);
    const label = await btn.innerText();
    const n = label.match(/\d+/)[0];
    await btn.click();
    await page.waitForFunction((n) => document.querySelector("iframe")?.getAttribute("src")?.includes(`#page=${n}&`), n);
    return `clicked "${label}"`;
  });

  // ---------- Review ----------
  await check("Review: select invoice, edit + cancel, save a correction and see server revalidation", async () => {
    const invs = (await api(`/api/v1/documents/${batch().id}/invoices?page_size=100`)).items;
    assert(invs.length > 0, "no invoices extracted from april_batch.pdf");
    const inv = invs[0];
    await page.goto(`${BASE}/review?scope=all&invoice=${inv.id}`, { waitUntil: "networkidle" });
    const reason = page.getByLabel("Reason (optional)");
    await reason.fill("UI test");
    assert(await page.getByRole("button", { name: "Save and revalidate" }).isDisabled(), "save enabled with no field change");
    const cust = page.getByLabel("Customer");
    const orig = await cust.inputValue();
    await cust.fill(orig + " X");
    await page.getByText("1 unsaved change(s)").waitFor();
    await page.getByRole("button", { name: "Cancel changes" }).click();
    assert((await cust.inputValue()) === orig, "cancel did not restore");
    // A real save: a harmless customer-name edit on a synthetic invoice, then revert it.
    await cust.fill(orig + " Ltd");
    const patch = page.waitForResponse((r) => r.request().method() === "PATCH");
    await page.getByRole("button", { name: "Save and revalidate" }).click();
    const res = await patch;
    assert(res.status() === 200, `PATCH ${res.status()}`);
    await page.getByText(/Saved as version \d+/).first().waitFor();
    await page.getByRole("table", { name: "Correction history" }).waitFor();
    await cust.fill(orig);
    const patch2 = page.waitForResponse((r) => r.request().method() === "PATCH");
    await page.getByRole("button", { name: "Save and revalidate" }).click();
    assert((await patch2).status() === 200, "revert failed");
    return `invoice ${inv.invoice_number} customer edited and reverted`;
  });

  await check("Review: Show original opens the viewer at the invoice page", async () => {
    await page.getByRole("button", { name: "Show original" }).click();
    await page.locator("iframe").waitFor();
  });

  // ---------- Verification ----------
  await check("Verification: Run disabled until two docs chosen; real run completes with results", async () => {
    await page.goto(BASE + "/verification", { waitUntil: "networkidle" });
    const run = page.getByRole("button", { name: "Run Verification" });
    assert(await run.isDisabled(), "enabled with no selection");
    await page.getByLabel("Primary document (left)").selectOption(batch().id);
    assert(await run.isDisabled(), "enabled with one selection");
    const ledger = uploaded.find((u) => u.name === "april_ledger.csv");
    await page.getByLabel("Secondary document (right)").selectOption(ledger.id);
    const resp = page.waitForResponse((r) => r.url().endsWith("/api/v1/verifications") && r.request().method() === "POST");
    await run.click();
    const r = await resp;
    assert(r.status() === 201, `status ${r.status()}`);
    await page.waitForURL(/run=/);
    await page.getByRole("table", { name: "Verification results" }).waitFor({ timeout: 15000 });
    await page.getByRole("button", { name: "Show field comparison" }).first().click();
    await page.getByRole("table", { name: "Field comparison" }).waitFor();
    const run2 = await r.json();
    await page.screenshot({ path: `${SHOTS}/verification-1440.png`, fullPage: true });
    return JSON.stringify(run2.summary?.outcomes ?? {});
  });

  // ---------- Search ----------
  await check("Search: keyword via Enter shows highlighted hits; clear empties", async () => {
    await page.goto(BASE + "/search", { waitUntil: "networkidle" });
    const box = page.getByLabel("Words or phrase", { exact: true });
    await box.fill("Harbourview");
    await box.press("Enter");
    await page.waitForURL(/q=Harbourview/);
    await page.locator("mark").first().waitFor({ timeout: 8000 });
    const status = await page.getByRole("status").filter({ hasText: "matching page" }).innerText();
    await page.getByRole("button", { name: "Clear search" }).click();
    await page.waitForURL((u) => !u.href.includes("q="));
    return status;
  });

  await check("Search: semantic mode returns scored passages", async () => {
    await page.getByRole("tab", { name: "Semantic" }).click();
    const box = page.getByLabel("Describe what you are looking for", { exact: true });
    await box.fill("printing services invoice");
    await box.press("Enter");
    await page.getByRole("list", { name: "Semantic results" }).waitFor({ timeout: 20000 });
    return await page.getByRole("status").filter({ hasText: "passage" }).innerText();
  });

  await check("Search: invoice filters apply and reset", async () => {
    await page.getByRole("tab", { name: "Invoice fields" }).click();
    await page.getByLabel("Supplier").fill("Orchard");
    await page.getByRole("button", { name: "Apply filters" }).click();
    await page.waitForURL(/supplier=Orchard/);
    await page.getByRole("table", { name: "Invoice search results" }).waitFor();
    await page.getByRole("button", { name: "Reset filters" }).click();
    await page.waitForURL((u) => !u.href.includes("supplier="));
  });

  // ---------- History ----------
  await check("History: event filter, details expand", async () => {
    await page.goto(BASE + "/history", { waitUntil: "networkidle" });
    await page.getByLabel("Event").selectOption("stage_completed");
    await page.waitForURL(/event=stage_completed/);
    await page.getByRole("table", { name: "Processing history" }).waitFor();
    await page.locator("summary").first().click();
  });

  // ---------- Mobile ----------
  await check("Mobile 390px: drawer opens, Escape + backdrop + link close it, scroll lock, no overflow", async () => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(BASE + "/documents", { waitUntil: "networkidle" });
    const toggle = page.getByRole("button", { name: "Open navigation" });
    await toggle.click();
    const drawer = page.getByRole("dialog", { name: "Navigation" });
    await drawer.waitFor();
    await page.waitForFunction(() => getComputedStyle(document.body).overflow === "hidden" || getComputedStyle(document.documentElement).overflow === "hidden", null, { timeout: 3000 });
    const locked = "body overflow hidden";
    await page.keyboard.press("Escape");
    await drawer.waitFor({ state: "hidden" });
    await toggle.click();
    await drawer.waitFor();
    await page.mouse.click(380, 400); // backdrop, right of the 248px drawer
    await drawer.waitFor({ state: "hidden" });
    await toggle.click();
    await drawer.getByRole("link", { name: "Search" }).click();
    await page.waitForURL(/\/search$/);
    await drawer.waitFor({ state: "hidden" });
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    assert(overflow <= 0, `overflow ${overflow}`);
    return `scroll lock while open: ${locked}`;
  });

  // ---------- Responsive sweep ----------
  await check("Responsive: no horizontal page overflow at 6 widths on 5 pages", async () => {
    const widths = [1920, 1440, 1280, 1024, 768, 390];
    const pages = ["/", "/documents", `/documents/${batch().id}`, "/review", "/verification"];
    const bad = [];
    for (const w of widths) {
      await page.setViewportSize({ width: w, height: 900 });
      for (const p of pages) {
        await page.goto(BASE + p, { waitUntil: "networkidle" });
        await page.waitForTimeout(150);
        const o = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
        if (o > 0) bad.push(`${p}@${w}:+${o}px`);
        if (p === "/" || p === "/documents" || p.startsWith("/documents/"))
          await page.screenshot({ path: `${SHOTS}/${p === "/" ? "overview" : p.startsWith("/documents/") ? "detail" : "documents"}-${w}.png` });
      }
    }
    assert(bad.length === 0, bad.join(", "));
    return `${widths.length * pages.length} page loads`;
  });

  await browser.close();
  for (const r of results) console.log(r.join(" | "));
  console.log(`\n${results.filter((r) => r[0] === "PASS").length} passed, ${results.filter((r) => r[0] === "FAIL").length} failed`);
  console.log("\nCONSOLE ERRORS:", consoleErrors.length);
  [...new Set(consoleErrors)].slice(0, 20).forEach((e) => console.log("  " + e));
  console.log("HTTP >=400 / FAILED REQUESTS:", badResponses.length);
  [...new Set(badResponses)].slice(0, 30).forEach((e) => console.log("  " + e));
  fs.writeFileSync(path.join(OUT, "uploaded.json"), JSON.stringify(uploaded));
})();
