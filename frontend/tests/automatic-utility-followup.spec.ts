import { expect, test } from "@playwright/test";

// Every spec shares one backend, so hand the next one the clean seed state back.
test.afterEach(async ({ request }) => {
  await request.post("http://127.0.0.1:8000/api/simulator/reset");
});

test("asks for utility estimate automatically and updates the same card without leaving the thread", async ({ page, request }) => {
  await request.post("http://127.0.0.1:8000/api/simulator/reset");
  await page.goto("/");
  await expect(page.getByText("50 approved listings")).toBeVisible();
  await page.getByRole("button", { name: "View details for West Coast Common Room", exact: true }).click();
  const detail = page.getByRole("region", { name: "Details for West Coast Common Room", exact: true });
  await detail.getByRole("tab", { name: "WhatsApp", exact: true }).click();
  const response = await request.post("http://127.0.0.1:8000/api/outreach/demo-reply", {
    data: { listing_id: "CSV_002", message_id: "UTILITY_BROWSER_SOURCE", text: "Utilities are separate." }
  });
  expect(response.ok()).toBeTruthy();
  await expect(detail.locator(".bubble.outbound")).toContainText("estimated monthly utility amount");
  await expect(detail.locator(".bubble.inbound").last()).toContainText("Utilities are around $80", { timeout: 15000 });
  await expect(detail.getByRole("tab", { name: "WhatsApp", exact: true })).toHaveAttribute("aria-selected", "true");
  const card = page.getByRole("article", { name: /West Coast Common Room/ });
  await expect(card).toContainText("~S$80/month (estimate)");
  await expect(detail.getByRole("button", { name: "Prepare follow-up", exact: true })).toHaveCount(0);
  await detail.getByRole("tab", { name: "Living Conditions", exact: true }).click();
  const row = detail.locator("tr").filter({ hasText: "Utility fee" });
  await expect(row).toContainText("Estimated");
  await expect(row).toContainText("MSG_");
  const otherCard = page.getByRole("article", { name: /Clementi Common Room/ });
  await expect(otherCard.locator(".fact").filter({ hasText: "Utility" })).toContainText("Unknown");
  await page.reload();
  await page.getByRole("button", { name: "View details for West Coast Common Room", exact: true }).click();
  await detail.getByRole("tab", { name: "WhatsApp", exact: true }).click();
  await expect(detail.locator(".bubble.outbound")).toHaveCount(1);
  await expect(detail.locator(".bubble.inbound")).toHaveCount(2);
});
