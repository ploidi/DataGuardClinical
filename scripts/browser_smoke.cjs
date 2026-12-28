const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { chromium } = require(process.env.DATAGUARD_PLAYWRIGHT || "playwright");
const root = path.join(__dirname, "..");
const output = fs.mkdtempSync(path.join(os.tmpdir(), "dataguard-browser-"));
const capture = process.env.DATAGUARD_CAPTURE;
if (capture) fs.mkdirSync(capture, { recursive: true });

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.DATAGUARD_CHROME, headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 1100 }, acceptDownloads: true });
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    page.on("console", message => { if (message.type() === "error") errors.push(message.text()); });
    await page.goto("http://127.0.0.1:8000/");
    await page.getByRole("button", { name: "Run sample" }).click();
    await page.locator("#metrics").getByText("80%", { exact: true }).waitFor();
    assert.equal(await page.locator("#finding-rows tr").count(), 6);
    if (capture) await page.screenshot({ path: path.join(capture, "validation-overview.png"), fullPage: true });
    await page.getByRole("button", { name: "Critical 2" }).click();
    await page.locator("#finding-pagination").getByText("1–2 of 2").waitFor();
    await page.getByRole("button", { name: "View", exact: true }).first().click();
    await page.getByRole("dialog").getByRole("heading", { name: "Record #8" }).waitFor();
    if (capture) await page.screenshot({ path: path.join(capture, "draft-details.png"), fullPage: true });
    await page.getByRole("button", { name: "Close details" }).click();
    const downloadEvent = page.waitForEvent("download");
    await page.getByRole("link", { name: "Download PDF report" }).click();
    await (await downloadEvent).saveAs(path.join(output, "download.pdf"));

    await page.getByRole("button", { name: "Compare runs" }).click();
    await page.getByRole("button", { name: "Run one-fix sample" }).click();
    await page.getByRole("status").getByText("Follow-up sample is ready to compare.").waitFor();
    await page.locator("#compare-form").getByRole("button", { name: "Compare runs" }).click();
    await page.locator("#comparison-results").getByText("80% → 83.33%", { exact: true }).waitFor();
    assert.equal(await page.locator("#comparison-rows").getByText("Closed", { exact: true }).count(), 1);
    assert.equal(await page.locator("#comparison-rows").getByText("Persistent", { exact: true }).count(), 5);
    if (capture) await page.screenshot({ path: path.join(capture, "compare-runs.png"), fullPage: true });
    await page.getByRole("button", { name: "Audit log" }).click();
    await page.getByText("validation.compared", { exact: true }).first().waitFor();
    if (capture) await page.screenshot({ path: path.join(capture, "draft-audit.png"), fullPage: true });

    await page.getByRole("button", { name: "Overview" }).click();
    await page.getByRole("button", { name: "New validation" }).click();
    await page.locator("#file").setInputFiles(path.join(root, "data", "visits_seeded.xlsx"));
    await page.getByRole("button", { name: "Inspect columns" }).click();
    await page.getByText("30 records detected.", { exact: false }).waitFor();
    await page.getByRole("button", { name: "Run validation" }).click();
    await page.locator("#run-label").getByText(/XLSX/).waitFor();
    assert.equal(await page.locator("#finding-rows tr").count(), 6);
    await page.getByRole("button", { name: "Rule configuration" }).click();
    const rules = JSON.parse(await page.locator("#rule-editor").inputValue());
    rules.find(rule => rule.id === "subject-required").severity = "low";
    await page.locator("#rule-editor").fill(JSON.stringify(rules, null, 2));
    await page.getByRole("button", { name: "Apply rule set" }).click();
    await page.getByRole("status").getByText("Rule set applied to new validations.").waitFor();
    await page.getByRole("button", { name: "Overview" }).click();
    await page.getByRole("button", { name: "Run sample" }).click();
    await page.getByRole("button", { name: "Low 2" }).waitFor();

    await page.setViewportSize({ width: 390, height: 844 });
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 390);
    assert.deepEqual(errors, []);
    console.log("Chromium smoke passed: sample, filters, detail, PDF download, comparison, audit, XLSX mapping, customized severity, mobile overflow.");
  } finally {
    await browser.close();
    fs.rmSync(output, { recursive: true, force: true });
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
