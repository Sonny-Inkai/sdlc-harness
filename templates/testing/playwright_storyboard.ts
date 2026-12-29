/**
 * Native Playwright User-Flow Step & Walkthrough Recorder (SDLC Harness v4.0 · Zero-NIH).
 *
 * Piggybacks on the single `@playwright/test` E2E run (0 extra browser pass, 0 LLM cost):
 * 1. Wraps each user action in official `test.step(...)` and attaches annotated JPEGs via
 *    `testInfo.attach(...)` so `npx playwright show-report` renders the full visual tree natively.
 * 2. Emits gitignored `WALKTHROUGH.md` + `manifest.json` + Scribe-style callout JPEGs under
 *    `test-results/storyboard/` (never dumping Base64 HTML into `docs/`).
 */

import fs from "node:fs";
import path from "node:path";
import { test, type Locator, type Page, type TestInfo } from "@playwright/test";

export interface StepOptions {
  where?: string;
  target?: string;
  expected?: string;
  highlight?: Locator;
  fullPage?: boolean;
}

export interface RecordedStep {
  stepNumber: number;
  globalStepNumber: number;
  kind: "navigate" | "fill" | "click" | "observe";
  action: string;
  where: string;
  target: string;
  expected: string;
  url: string;
  viewport: string;
  imageFile: string;
}

export interface RecordedFlow {
  id: string;
  index: number;
  title: string;
  persona: string;
  summary: string;
  steps: RecordedStep[];
}

export interface StoryboardOptions {
  projectTitle: string;
  subtitle?: string;
  appUrl?: string;
  outputDir: string;
  testInfo?: TestInfo;
}

const OVERLAY_ID = "__harness_storyboard_overlay__";

async function injectCalloutOverlay(
  page: Page,
  locator: Locator | undefined,
  stepNum: number,
  showClickDot: boolean,
): Promise<void> {
  if (!locator) return;
  try {
    await locator.first().scrollIntoViewIfNeeded({ timeout: 2500 });
  } catch {
    // Element may already be fixed or inside a custom scroll container.
  }
  const box = await locator.first().boundingBox().catch(() => null);
  if (!box || box.width <= 0 || box.height <= 0) return;

  await page.evaluate(
    ({ rect, badgeNum, clickDot, overlayId }) => {
      document.getElementById(overlayId)?.remove();
      const vw = window.innerWidth;
      const vh = window.innerHeight;
      const pad = 5;
      const rx = Math.max(2, rect.x - pad);
      const ry = Math.max(2, rect.y - pad);
      const rw = Math.min(vw - rx - 2, rect.width + pad * 2);
      const rh = Math.min(vh - ry - 2, rect.height + pad * 2);

      const badgeR = 14;
      const bx = Math.min(vw - badgeR - 6, Math.max(badgeR + 6, rx));
      const by = ry >= badgeR + 8 ? ry - 4 : Math.min(vh - badgeR - 6, ry + rh + 4);
      const cx = Math.min(vw - 12, Math.max(12, rect.x + Math.min(rect.width * 0.72, rect.width - 10)));
      const cy = Math.min(vh - 12, Math.max(12, rect.y + rect.height * 0.55));

      const host = document.createElement("div");
      host.id = overlayId;
      host.setAttribute("aria-hidden", "true");
      host.style.cssText =
        "position:fixed;inset:0;pointer-events:none;z-index:2147483647;overflow:hidden;";

      const dotMarkup = clickDot
        ? `<circle cx="${cx}" cy="${cy}" r="13" fill="rgba(234,88,12,0.22)" stroke="#ffffff" stroke-width="1.5"/>` +
          `<circle cx="${cx}" cy="${cy}" r="5.5" fill="#ea580c" stroke="#ffffff" stroke-width="2"/>`
        : "";

      host.innerHTML = `<svg width="${vw}" height="${vh}" viewBox="0 0 ${vw} ${vh}" xmlns="http://www.w3.org/2000/svg">
        <rect x="${rx}" y="${ry}" width="${rw}" height="${rh}" rx="10" fill="rgba(234,88,12,0.06)" stroke="#ffffff" stroke-width="5"/>
        <rect x="${rx}" y="${ry}" width="${rw}" height="${rh}" rx="10" fill="none" stroke="#ea580c" stroke-width="3"/>
        ${dotMarkup}
        <circle cx="${bx}" cy="${by}" r="${badgeR}" fill="#ea580c" stroke="#ffffff" stroke-width="2.5"/>
        <text x="${bx}" y="${by + 4.5}" text-anchor="middle" fill="#ffffff" font-family="system-ui,-apple-system,sans-serif" font-size="13" font-weight="700">${badgeNum}</text>
      </svg>`;
      document.body.appendChild(host);
    },
    { rect: box, badgeNum: stepNum, clickDot: showClickDot, overlayId: OVERLAY_ID },
  );
}

async function removeCalloutOverlay(page: Page): Promise<void> {
  await page
    .evaluate((id) => {
      document.getElementById(id)?.remove();
    }, OVERLAY_ID)
    .catch(() => {
      // Safe to ignore if navigation occurred during click.
    });
}

export class StoryboardFlowRecorder {
  constructor(
    private readonly parent: UserFlowStoryboard,
    public readonly record: RecordedFlow,
  ) {}

  private async snap(
    page: Page,
    kind: RecordedStep["kind"],
    action: string,
    opts: StepOptions,
    highlightLocator?: Locator,
    showClickDot = false,
  ): Promise<void> {
    const stepNumber = this.record.steps.length + 1;
    const globalStepNumber = this.parent.nextGlobalStep();
    const vp = page.viewportSize() || { width: 1440, height: 900 };
    const imageFile = `${this.record.id}-step-${String(stepNumber).padStart(2, "0")}.jpg`;
    const imagePath = path.join(this.parent.outputDir, imageFile);

    try {
      await injectCalloutOverlay(page, highlightLocator, stepNumber, showClickDot);
      const buf = await page.screenshot({
        path: imagePath,
        type: "jpeg",
        quality: 80,
        fullPage: Boolean(opts.fullPage),
        animations: "disabled",
      });
      if (this.parent.testInfo) {
        await this.parent.testInfo.attach(
          `[Flow ${this.record.index}.${stepNumber}] ${action}`,
          { body: buf, contentType: "image/jpeg" },
        );
      }
      this.record.steps.push({
        stepNumber,
        globalStepNumber,
        kind,
        action,
        where: opts.where || "",
        target: opts.target || "",
        expected: opts.expected || "",
        url: page.url(),
        viewport: `${vp.width}x${vp.height}`,
        imageFile,
      });
    } finally {
      await removeCalloutOverlay(page);
    }
  }

  async navigate(page: Page, url: string, action: string, opts: StepOptions = {}): Promise<void> {
    const stepNo = this.record.steps.length + 1;
    await test.step(`[Flow ${this.record.index}.${stepNo}] ${action}`, async () => {
      await page.goto(url, { waitUntil: "networkidle" });
      await this.snap(page, "navigate", action, opts, opts.highlight, false);
    });
  }

  async fill(
    page: Page,
    locator: Locator,
    value: string,
    action: string,
    opts: StepOptions = {},
  ): Promise<void> {
    const stepNo = this.record.steps.length + 1;
    await test.step(`[Flow ${this.record.index}.${stepNo}] ${action}`, async () => {
      await locator.first().fill(value);
      await this.snap(page, "fill", action, opts, opts.highlight || locator, false);
    });
  }

  async click(
    page: Page,
    locator: Locator,
    action: string,
    opts: StepOptions = {},
  ): Promise<void> {
    const stepNo = this.record.steps.length + 1;
    await test.step(`[Flow ${this.record.index}.${stepNo}] ${action}`, async () => {
      await this.snap(page, "click", action, opts, opts.highlight || locator, true);
      await locator.first().click();
    });
  }

  async observe(page: Page, action: string, opts: StepOptions = {}): Promise<void> {
    const stepNo = this.record.steps.length + 1;
    await test.step(`[Flow ${this.record.index}.${stepNo}] ${action}`, async () => {
      await this.snap(page, "observe", action, opts, opts.highlight, false);
    });
  }
}

export class UserFlowStoryboard {
  public readonly outputDir: string;
  public readonly testInfo?: TestInfo;
  private readonly projectTitle: string;
  private readonly subtitle: string;
  private readonly appUrl: string;
  private readonly flows: RecordedFlow[] = [];
  private globalCounter = 0;

  constructor(opts: StoryboardOptions) {
    this.projectTitle = opts.projectTitle;
    this.subtitle =
      opts.subtitle ||
      "Minh chứng hành trình người dùng thực tế — chụp & khoanh điểm bấm trực tiếp từ Playwright E2E";
    this.appUrl = opts.appUrl || "";
    this.outputDir = opts.outputDir;
    this.testInfo = opts.testInfo;
    fs.mkdirSync(this.outputDir, { recursive: true });
  }

  nextGlobalStep(): number {
    this.globalCounter += 1;
    return this.globalCounter;
  }

  flow(meta: { id: string; title: string; persona: string; summary: string }): StoryboardFlowRecorder {
    const rec: RecordedFlow = {
      id: meta.id,
      index: this.flows.length + 1,
      title: meta.title,
      persona: meta.persona,
      summary: meta.summary,
      steps: [],
    };
    this.flows.push(rec);
    return new StoryboardFlowRecorder(this, rec);
  }

  writeArtifacts(paths: { markdownPath?: string; manifestPath?: string } = {}): void {
    const manifestFile = paths.manifestPath || path.join(this.outputDir, "manifest.json");
    const markdownFile = paths.markdownPath || path.join(this.outputDir, "WALKTHROUGH.md");
    const totalSteps = this.flows.reduce((acc, f) => acc + f.steps.length, 0);
    const generatedAt = new Date().toISOString();

    const manifestPayload = {
      schema_version: "2.0",
      project: this.projectTitle,
      app_url: this.appUrl,
      generated_at: generatedAt,
      total_flows: this.flows.length,
      total_steps: totalSteps,
      flows: this.flows.map((f) => ({
        id: f.id,
        index: f.index,
        title: f.title,
        persona: f.persona,
        summary: f.summary,
        step_count: f.steps.length,
        steps: f.steps,
      })),
    };
    fs.mkdirSync(path.dirname(manifestFile), { recursive: true });
    fs.writeFileSync(manifestFile, JSON.stringify(manifestPayload, null, 2), "utf-8");

    fs.mkdirSync(path.dirname(markdownFile), { recursive: true });
    fs.writeFileSync(markdownFile, this.renderMarkdown(markdownFile, totalSteps, generatedAt), "utf-8");
  }

  private renderMarkdown(markdownFile: string, totalSteps: number, generatedAt: string): string {
    const mdDir = path.dirname(markdownFile);
    const lines: string[] = [
      `# ${this.projectTitle}`,
      "",
      `> ${this.subtitle}`,
      `> **Tổng hợp:** \`${this.flows.length}\` luồng người dùng · \`${totalSteps}\` bước chụp thực tế · Sinh lúc \`${generatedAt.slice(0, 19)}Z\``,
      this.appUrl ? `> **URL ứng dụng:** ${this.appUrl}` : "",
      "",
      "## Summary — Bản đồ luồng đã kiểm chứng",
      "",
      "| # | Luồng người dùng | Vai trò | Số bước |",
      "| :--- | :--- | :--- | ---: |",
      ...this.flows.map((f) => `| ${f.index} | **${f.title}** | ${f.persona} | ${f.steps.length} |`),
      "",
      "## Evidence — Chi tiết từng bước thao tác",
      "",
    ].filter((ln, idx, arr) => !(ln === "" && arr[idx - 1] === ""));

    for (const f of this.flows) {
      lines.push(`### Luồng ${f.index}: ${f.title}`);
      lines.push(`* **Vai trò:** ${f.persona}`);
      lines.push(`* **Mục tiêu:** ${f.summary}`);
      lines.push("");
      for (const s of f.steps) {
        const relImg = path
          .relative(mdDir, path.join(this.outputDir, s.imageFile))
          .split(path.sep)
          .join("/");
        const details = [
          s.where ? `Tại: *${s.where}*` : "",
          s.target ? `Tác động: **${s.target}**` : "",
          s.expected ? `Kết quả: ${s.expected}` : "",
        ]
          .filter(Boolean)
          .join(" · ");
        lines.push(`#### Bước ${f.index}.${s.stepNumber} — ${s.action}`);
        if (details) lines.push(`${details}`);
        lines.push("");
        lines.push(`![Bước ${f.index}.${s.stepNumber}: ${s.action}](${relImg})`);
        lines.push("");
      }
    }

    lines.push("## Interactive Playwright Report");
    lines.push("");
    lines.push("- Mở bảng điều khiển cây bước + ảnh gốc của Playwright: `npx playwright show-report e2e/playwright-report`");
    lines.push("- Khi có bước lỗi, mở trình tua chấm đỏ (Trace Viewer): `npx playwright show-trace` trên tệp `trace.zip` tương ứng.");
    lines.push("");
    return lines.join("\n");
  }
}
