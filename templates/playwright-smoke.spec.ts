/**
 * Portable 3-Viewport Visual + Computed-Geometry E2E Smoke Template (v4.0).
 *
 * Enforces Gate 4 invariants across Desktop (1440x900), Enterprise Laptop (1366x768),
 * and Mobile (390x844) in Light & Dark modes:
 * - Supports `APP_ROUTES=/campaigns,/kyc` for fast targeted single-route checks on S/M-Quick edits
 * - Zero uncaught page errors or console.error events
 * - Zero horizontal overflow on any viewport
 * - Zero primary navigation sidebar vertical overflow at 1366x768 laptop height
 * - Zero vertical OR horizontal scroll-traps inside compact headers/tablists/toggle groups
 * - Zero nested interactive elements or unlabeled visible icon-only buttons
 * - Saves screenshots to `test-results/visual-gate/` for Gate 4, Gate 5 & `visual-explainer` handoff
 * - Tip (Windows/CI): Set `channel: process.env.PW_CHANNEL || 'chrome'` in `playwright.config.ts`
 *   to reuse local headless Chrome with ephemeral context (0 profile conflict, 0 150MB browser download).
 */

import fs from 'node:fs';
import path from 'node:path';
import { expect, test } from '@playwright/test';

const BASE_URL = (process.env.APP_BASE_URL ?? 'http://127.0.0.1:8000').replace(/\/+$/, '');
const RAW_ROUTES = (process.env.APP_ROUTES ?? '')
  .split(',')
  .map((r) => r.trim())
  .filter(Boolean);
const ROUTES = RAW_ROUTES.length > 0 ? RAW_ROUTES : ['/'];
const SHOT_DIR = path.resolve(process.cwd(), 'test-results', 'visual-gate');

const MATRIX = [
  { name: 'desktop-light', width: 1440, height: 900, colorScheme: 'light' as const },
  { name: 'desktop-dark', width: 1440, height: 900, colorScheme: 'dark' as const },
  { name: 'laptop-1366-light', width: 1366, height: 768, colorScheme: 'light' as const },
  { name: 'mobile-390-light', width: 390, height: 844, colorScheme: 'light' as const },
];

test.describe('Critical User Journey & Visual Geometry Gate (Gate 4)', () => {
  test.beforeAll(() => {
    fs.mkdirSync(SHOT_DIR, { recursive: true });
  });

  ROUTES.forEach((route, idx) => {
    const clean = route === '/' ? 'root' : route.replace(/[^a-z0-9]+/gi, '-').replace(/^-|-$/g, '') || 'route';
    const slug = ROUTES.length > 1 ? `r${idx}-${clean}` : clean;
    for (const vp of MATRIX) {
      test(`${route} renders cleanly at ${vp.name} (${vp.width}x${vp.height})`, async ({ page }) => {
        const consoleErrors: string[] = [];
        const pageErrors: string[] = [];

        page.on('console', (msg) => {
          if (msg.type() === 'error') consoleErrors.push(msg.text());
        });
        page.on('pageerror', (err) => pageErrors.push(err.message));

        await page.emulateMedia({ colorScheme: vp.colorScheme });
        await page.setViewportSize({ width: vp.width, height: vp.height });
        const targetUrl = /^https?:\/\//i.test(route)
          ? route
          : `${BASE_URL}${route.startsWith('/') ? route : `/${route}`}`;
        const response = await page.goto(targetUrl, { waitUntil: 'networkidle' });
        expect(response?.ok()).toBeTruthy();

        const metrics = await page.evaluate(() => {
          const isVisible = (el: HTMLElement): boolean => {
            const cs = getComputedStyle(el);
            if (cs.display === 'none' || cs.visibility === 'hidden' || Number(cs.opacity) === 0) {
              return false;
            }
            if (el.closest('[aria-hidden="true"], [inert]')) return false;
            const rect = el.getBoundingClientRect();
            return rect.width > 0 && rect.height > 0;
          };

          const bodyLen = (document.body.innerText || '').trim().length;
          const overflowX = document.documentElement.scrollWidth - window.innerWidth;

          // Detect interactive controls clipped past an overflow-hidden ancestor or viewport edge
          const clippedInteractive: string[] = [];
          document
            .querySelectorAll<HTMLElement>('button, a[href], [role="tab"], [role="button"]')
            .forEach((el) => {
              if (!isVisible(el)) return;
              const rect = el.getBoundingClientRect();
              if (rect.width < 12 || rect.height < 12) return;
              let clipRight = window.innerWidth;
              let cur = el.parentElement;
              while (cur && cur !== document.body) {
                const pcs = getComputedStyle(cur);
                if (pcs.overflowX === 'hidden' || pcs.overflowX === 'clip') {
                  clipRight = Math.min(clipRight, cur.getBoundingClientRect().right);
                }
                cur = cur.parentElement;
              }
              if (rect.right > clipRight + 2) {
                clippedInteractive.push((el.innerText || el.getAttribute('aria-label') || el.tagName).trim().slice(0, 32));
              }
            });

          // Detect vertical OR visible horizontal scroll-traps on compact strips
          const tabTraps: string[] = [];
          const horizTraps: string[] = [];
          document
            .querySelectorAll<HTMLElement>(
              '[role="tablist"], [data-slot="toggle-group"], [data-slot="card-action"], [data-slot="card-header"]',
            )
            .forEach((el) => {
              if (!isVisible(el)) return;
              const cs = getComputedStyle(el);
              const scrollsY = cs.overflowY === 'auto' || cs.overflowY === 'scroll';
              if (el.clientHeight > 0 && el.clientHeight <= 56 && scrollsY && el.scrollHeight > el.clientHeight + 2) {
                tabTraps.push(el.textContent?.trim().slice(0, 40) || el.tagName);
              }
              const scrollsX = cs.overflowX === 'auto' || cs.overflowX === 'scroll';
              const hidesScrollbar = cs.scrollbarWidth === 'none';
              if (
                el.clientHeight > 0 &&
                el.clientHeight <= 72 &&
                scrollsX &&
                !hidesScrollbar &&
                el.scrollWidth > el.clientWidth + 2
              ) {
                horizTraps.push(el.textContent?.trim().slice(0, 40) || el.tagName);
              }
            });

          // Detect primary navigation sidebar vertical clipping on desktop/laptop viewports
          const sidebarOverflows: number[] = [];
          if (window.innerWidth >= 1024) {
            document
              .querySelectorAll<HTMLElement>('[data-sidebar="content"], aside:has(nav)')
              .forEach((el) => {
                if (!isVisible(el)) return;
                if (el.clientHeight > 0 && el.scrollHeight > el.clientHeight + 4) {
                  sidebarOverflows.push(el.scrollHeight - el.clientHeight);
                }
              });
          }

          // Detect nested interactive elements & unlabeled visible icon-only buttons
          const nestedInteractive = document.querySelectorAll(
            'button button, a button, button a, [role="button"] button',
          ).length;
          let unlabeledButtons = 0;
          document.querySelectorAll<HTMLElement>('button, [role="button"]').forEach((btn) => {
            if (!isVisible(btn)) return;
            const labelledBy = btn.getAttribute('aria-labelledby');
            const refText = labelledBy
              ? labelledBy
                .split(/\s+/)
                .map((id) => document.getElementById(id)?.textContent || '')
                .join(' ')
                .trim()
              : '';
            const mediaAlt =
              btn.querySelector<HTMLImageElement>('img[alt]')?.alt?.trim() ||
              btn.querySelector('svg title')?.textContent?.trim() ||
              '';
            const label = (
              btn.innerText ||
              btn.getAttribute('aria-label') ||
              btn.getAttribute('title') ||
              refText ||
              mediaAlt
            ).trim();
            if (!label) unlabeledButtons += 1;
          });

          // Computed-DOM Visual Craft Checks (catches wrapped pills, multi-row tablists & border-soup)
          const wrappedPills: string[] = [];
          document.querySelectorAll<HTMLElement>('[data-slot="badge"], [role="tab"]').forEach((pill) => {
            if (!isVisible(pill)) return;
            const cs = getComputedStyle(pill);
            const lh = parseFloat(cs.lineHeight) || parseFloat(cs.fontSize) * 1.4 || 16;
            const padY = (parseFloat(cs.paddingTop) || 0) + (parseFloat(cs.paddingBottom) || 0);
            if (pill.getBoundingClientRect().height > lh * 1.75 + padY + 2) {
              wrappedPills.push((pill.innerText || '').trim().slice(0, 36));
            }
          });

          const wrappedTablists: string[] = [];
          if (window.innerWidth >= 1024) {
            document.querySelectorAll<HTMLElement>('[role="tablist"]').forEach((tl) => {
              if (!isVisible(tl)) return;
              const cs = getComputedStyle(tl);
              if (cs.flexDirection === 'column') return;
              const tabs = Array.from(tl.querySelectorAll<HTMLElement>('[role="tab"]')).filter(isVisible);
              if (tabs.length >= 2) {
                const tops = new Set(tabs.map((t) => Math.round(t.getBoundingClientRect().top / 6)));
                if (tops.size > 1) {
                  wrappedTablists.push((tl.innerText || '').trim().slice(0, 40));
                }
              }
            });
          }

          // Detect excessive 4-deep nested 4-sided bordered boxes (Border Fatigue / Box-Inside-Box soup)
          // Note: 1-sided hairline dividers (border-b, border-t, divide-x) are allowed and encouraged.
          const isFourSidedBox = (el: HTMLElement): boolean => {
            const cs = getComputedStyle(el);
            return (
              (parseFloat(cs.borderTopWidth) || 0) >= 1 &&
              (parseFloat(cs.borderRightWidth) || 0) >= 1 &&
              (parseFloat(cs.borderBottomWidth) || 0) >= 1 &&
              (parseFloat(cs.borderLeftWidth) || 0) >= 1 &&
              cs.borderTopStyle !== 'none' &&
              cs.borderTopColor !== 'rgba(0, 0, 0, 0)' &&
              cs.borderTopColor !== 'transparent'
            );
          };
          let deepNestedBorders = 0;
          document.querySelectorAll<HTMLElement>('main *, [data-slot="card"] *').forEach((el) => {
            if (!isVisible(el) || !isFourSidedBox(el)) return;
            if (
              el.matches(
                'input, select, textarea, button, code, kbd, pre, td, th, tr, table, [data-slot="badge"], [role="switch"], [role="checkbox"]',
              )
            ) {
              return;
            }
            let depth = 0;
            let cur = el.parentElement;
            while (cur && cur !== document.body) {
              if (isFourSidedBox(cur) && !cur.matches('td, th, tr, table')) depth += 1;
              cur = cur.parentElement;
            }
            if (depth >= 3) deepNestedBorders += 1;
          });

          return {
            bodyLen,
            overflowX,
            clippedInteractive,
            tabTraps,
            horizTraps,
            sidebarOverflows,
            nestedInteractive,
            unlabeledButtons,
            wrappedPills,
            wrappedTablists,
            deepNestedBorders,
          };
        });

        await page.screenshot({
          path: path.join(SHOT_DIR, `${slug}-${vp.name}.png`),
          fullPage: false,
        });

        expect(metrics.bodyLen, 'Rendered page must contain real content').toBeGreaterThan(20);
        expect(metrics.overflowX, `Horizontal overflow at ${vp.name}`).toBeLessThanOrEqual(1);
        expect(metrics.clippedInteractive, `Clipped interactive controls at ${vp.name}`).toEqual([]);
        expect(metrics.tabTraps, `Vertical scroll-trap in tab/toggle bar at ${vp.name}`).toEqual([]);
        expect(metrics.horizTraps, `Horizontal scrollbar trap in compact strip at ${vp.name}`).toEqual([]);
        expect(metrics.sidebarOverflows, `Sidebar vertical overflow at ${vp.name}`).toEqual([]);
        expect(metrics.nestedInteractive, 'Nested interactive controls').toBe(0);
        expect(metrics.unlabeledButtons, 'Unlabeled visible buttons').toBe(0);
        expect(metrics.wrappedPills, `Multiline wrapped badges/tabs at ${vp.name}`).toEqual([]);
        expect(metrics.wrappedTablists, `Wrapped multi-row tablist on desktop at ${vp.name}`).toEqual([]);
        expect(metrics.deepNestedBorders, `4+ deep nested bordered box soup at ${vp.name}`).toBe(0);
        expect(pageErrors, `Uncaught page errors: ${pageErrors.join('; ')}`).toEqual([]);
        expect(consoleErrors, `Console errors: ${consoleErrors.join('; ')}`).toEqual([]);
      });
    }
  });
});
