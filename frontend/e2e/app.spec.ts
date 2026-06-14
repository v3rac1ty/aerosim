import { test, expect } from "@playwright/test";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const FIXTURE_STL = join(dirname(fileURLToPath(import.meta.url)), "fixtures", "tetra.stl");

// These smoke tests exercise the UI without requiring a live backend.
// Backend-dependent flows (upload -> results) run in CI where the API is up.

test("app renders three-panel dashboard", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByText("AeroSim Pro")).toBeVisible();
  await expect(page.getByTestId("dropzone")).toBeVisible();
  await expect(page.getByTestId("run-button")).toBeVisible();
});

test("run button is disabled until an STL is loaded", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByTestId("run-button")).toBeDisabled();
});

test("wind rose drag updates yaw value", async ({ page }) => {
  await page.goto("/");
  const yaw = page.getByTestId("yaw-input");
  await expect(yaw).toHaveValue("0");

  const rose = page.getByTestId("wind-rose");
  const box = (await rose.boundingBox())!;
  // Click on the right edge -> ~90 degrees (East).
  await page.mouse.click(box.x + box.width - 6, box.y + box.height / 2);
  const value = Number(await yaw.inputValue());
  expect(value).toBeGreaterThan(60);
  expect(value).toBeLessThan(120);
});

test("speed slider updates the numeric input", async ({ page }) => {
  await page.goto("/");
  const slider = page.getByTestId("speed-slider");
  await slider.focus();
  await slider.fill("250");
  await expect(page.getByText(/Wind Speed — 250 km\/h/)).toBeVisible();
});

test("cornering toggle reveals lateral g", async ({ page }) => {
  await page.goto("/");
  await page.getByTestId("cornering-toggle").check();
  await expect(page.getByTestId("lateral-g")).toBeVisible();
});

test("residual chart shows a waiting placeholder before any solve", async ({ page }) => {
  await page.goto("/");
  const chart = page.getByTestId("residual-chart");
  await expect(chart).toBeVisible();
  await expect(chart).toContainText("Waiting for solver");
});

test("uploading an STL renders the 3D viewer canvas", async ({ page }) => {
  await page.goto("/");
  await page.getByTestId("file-input").setInputFiles(FIXTURE_STL);

  // The Three.js renderer appends a <canvas> into the viewer mount point.
  const canvas = page.getByTestId("viewer-canvas").locator("canvas");
  await expect(canvas).toBeVisible();

  // Run button becomes enabled once geometry is loaded.
  await expect(page.getByTestId("run-button")).toBeEnabled();
});

test("view-mode toolbar switches the active mode", async ({ page }) => {
  await page.goto("/");
  await page.getByTestId("file-input").setInputFiles(FIXTURE_STL);

  const pressure = page.getByTestId("view-mode-pressure");
  await pressure.click();
  await expect(pressure).toHaveClass(/bg-accent/);

  const streamlines = page.getByTestId("view-mode-streamlines");
  await streamlines.click();
  await expect(streamlines).toHaveClass(/bg-accent/);
  await expect(pressure).not.toHaveClass(/bg-accent/);
});

test("keyboard shortcut F (fit) does not throw with geometry loaded", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/");
  await page.getByTestId("file-input").setInputFiles(FIXTURE_STL);
  await expect(page.getByTestId("viewer-canvas").locator("canvas")).toBeVisible();
  await page.keyboard.press("f");
  await page.keyboard.press("r");
  expect(errors).toEqual([]);
});
