import { test, expect } from "@playwright/test";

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
