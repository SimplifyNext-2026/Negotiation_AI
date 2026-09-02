import { expect, test } from "@playwright/test";

// Issue #26: a reload must recover the session's search, because that is how a
// judge gets back into the demo after the backend is restarted.
test.describe("session survives a browser reload", () => {
  test.use({ viewport: { width: 1280, height: 900 } });

  test("restores the searched listings and keeps the session id", async ({ page }) => {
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
    await expect(page.getByLabel("Chat transcript")).toContainText(
      "approved listings match the basic requirements"
    );

    expect(await page.getByRole("article").count()).toBeGreaterThan(0);

    // The reply states how many listings matched. A restored session shows that
    // whole matched set, the same as any realtime refresh does - not the top-5
    // slice the chat response carries, and not the full 50-listing import.
    const transcript = await page.getByLabel("Chat transcript").innerText();
    const matched = Number(/(\d+) approved listings match/.exec(transcript)?.[1]);
    expect(matched).toBeGreaterThan(0);
    expect(matched).toBeLessThan(50);

    const sessionId = await page.evaluate(() =>
      window.localStorage.getItem("rental-finder.session-id")
    );
    expect(sessionId).toBeTruthy();

    await page.reload();
    await expect(page.getByText("50 approved listings")).toBeVisible();

    // The same session id, so the backend can still find the stored policy.
    await expect
      .poll(async () => page.evaluate(() =>
        window.localStorage.getItem("rental-finder.session-id")
      ))
      .toBe(sessionId);

    // The filtered result set comes back rather than the full 50-listing import.
    await expect(page.getByRole("status")).toContainText("Restored your previous search");
    await expect.poll(async () => page.getByRole("article").count()).toBe(matched);
  });

  test("Reset demo starts a clean session instead of restoring", async ({ page }) => {
    await page.route("https://images.unsplash.com/**", (route) => route.abort());
    await page.goto("/");
    await expect(page.getByText("50 approved listings")).toBeVisible();

    const messageInput = page.getByRole("textbox", { name: "Message" });
    await messageInput.fill("Clementi under S$1,400");
    await page.getByRole("button", { name: "Send message" }).click();
    await expect(page.getByLabel("Chat transcript")).toContainText(
      "approved listings match the basic requirements"
    );
    const sessionId = await page.evaluate(() =>
      window.localStorage.getItem("rental-finder.session-id")
    );

    await page.getByRole("button", { name: "Reset demo (demo only)" }).click();
    await expect(page.getByText("Demo reset complete.")).toBeVisible();

    await expect
      .poll(async () => page.evaluate(() =>
        window.localStorage.getItem("rental-finder.session-id")
      ))
      .not.toBe(sessionId);

    await page.reload();
    await expect(page.getByText("50 approved listings")).toBeVisible();
    await expect(page.getByText("Restored your previous search")).toHaveCount(0);
  });
});
