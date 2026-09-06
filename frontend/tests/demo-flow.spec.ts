import { expect, test } from "@playwright/test";

test.describe("seeded end-to-end demo path", () => {
  test.use({ viewport: { width: 1280, height: 900 } });

  test.beforeEach(async ({ request }) => {
    expect((await request.post("http://127.0.0.1:8000/api/simulator/reset")).ok()).toBe(true);
  });

  test("moves from import and budget follow-up to confirmed facts and card state", async ({ page }) => {
    await page.route("https://images.unsplash.com/**", (route) => route.abort());
    await page.goto("/");

    await expect(page.getByText("50 approved listings")).toBeVisible();
    const messageInput = page.getByRole("textbox", { name: "Message" });

    await messageInput.fill("Find rooms near Clementi above S$1,000");
    await page.getByRole("button", { name: "Send message" }).click();
    await expect(page.getByLabel("Chat transcript")).toContainText(
      "The maximum monthly rent is missing. What is your upper budget?"
    );

    await messageInput.fill("S$1,400");
    await page.getByRole("button", { name: "Send message" }).click();
    await expect(page.getByLabel("Chat transcript")).toContainText("approved listings match the basic requirements");

    const matchesFilter = page.getByRole("button", { name: "Matches" });
    await expect(matchesFilter).toBeVisible();
    await matchesFilter.click();
    await expect(matchesFilter).toHaveAttribute("aria-pressed", "true");

    const listingCard = page.getByRole("article", { name: /Clementi Common Room/ });
    await expect(listingCard).toBeVisible();
    // Completion legitimately leaves the Matches filter; keep the cycle visible.
    await page.getByRole("button", { name: "All", exact: true }).click();
    await page.getByRole("button", { name: "View details for Clementi Common Room" }).click();

    await page.getByRole("button", { name: "Contact selected" }).click();
    await expect(page.getByText(/1 sent; 0 failed; 1 waiting/)).toBeVisible();
    // The automatic worker can already have replied before the next render.
    await expect(listingCard).toContainText("Contact: Information complete");

    await page.getByRole("button", { name: "Apply demo replies" }).click();
    await expect(page.getByText("3 replies applied; 1 need follow-up; 0 skipped")).toBeVisible();
    const completeFilter = page.getByRole("button", { name: "Information complete" });
    await completeFilter.click();
    await expect(completeFilter).toHaveAttribute("aria-pressed", "true");
    await expect(listingCard).toContainText("Contact: Information complete");

    const progress = page.getByRole("progressbar", { name: "Facts confirmed for Clementi Common Room" });
    await expect(progress).toHaveAttribute("aria-valuenow", "8");
    await expect(progress).toHaveAttribute("aria-valuemax", "8");

    const cookingRow = page.locator(".table tbody tr").filter({ hasText: "Cooking" });
    await expect(cookingRow).toContainText("Yes");
    await expect(cookingRow).toContainText("Confirmed");

    await page.getByRole("tab", { name: "Messages" }).click();
    await expect(page.locator(".bubble.outbound")).toContainText("Could you please confirm");
    await expect(page.locator(".bubble.inbound")).toContainText("Cooking is okay");
  });

  test("restores the running UI and backend to the clean seed state", async ({ page }) => {
    await page.route("https://images.unsplash.com/**", (route) => route.abort());
    await page.goto("/");

    const resetButton = page.getByRole("button", { name: "Reset demo (demo only)" });
    await resetButton.click();
    await expect(page.locator(".resetNotice")).toContainText(
      "Demo reset complete. 50 seed listings loaded."
    );

    const messageInput = page.getByRole("textbox", { name: "Message" });
    const request = "Find rooms near Clementi under S$1,400";
    await messageInput.fill(request);
    await page.getByRole("button", { name: "Send message" }).click();
    await expect(page.getByLabel("Chat transcript")).toContainText(
      "approved listings match the basic requirements"
    );

    await page.getByRole("button", { name: "Apply demo replies" }).click();
    await expect(page.getByText("3 replies applied; 1 need follow-up; 0 skipped")).toBeVisible();
    const completeFilter = page.getByRole("button", { name: "Information complete" });
    await completeFilter.click();
    await expect(page.getByRole("article", { name: /Clementi Common Room/ })).toContainText(
      "Contact: Information complete"
    );

    await resetButton.click();

    await expect(page.locator(".resetNotice")).toContainText(
      "Demo reset complete. 50 seed listings loaded."
    );
    await expect(page.getByText("50 approved listings")).toBeVisible();
    await expect(page.getByRole("button", { name: "All", pressed: true })).toBeVisible();
    const transcript = page.getByLabel("Chat transcript");
    await expect(transcript).toContainText(
      "Tell me your preferred area, monthly budget, and living requirements."
    );
    await expect(transcript).not.toContainText(request);
    await expect(page.getByText("3 replies applied; 1 need follow-up; 0 skipped")).toHaveCount(0);

    const resetCard = page.getByRole("article", { name: /Clementi Common Room/ });
    await expect(resetCard).toContainText("Contact: Validated");
    await expect(
      page.getByRole("progressbar", { name: "Facts confirmed for Clementi Common Room" })
    ).toHaveAttribute("aria-valuenow", "1");
  });
});
