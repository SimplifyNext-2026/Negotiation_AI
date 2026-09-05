import { expect, test } from "@playwright/test";

test("offline broker loop, approvals, ranked deals, reload and reset", async ({ page, request }) => {
  const response = await request.post("http://127.0.0.1:8000/api/simulator/reset");
  expect(response.ok()).toBeTruthy();
  const externalRequests: string[] = [];
  await page.route("**/*", route => {
    const url = new URL(route.request().url());
    if (!["127.0.0.1", "localhost"].includes(url.hostname)) {
      externalRequests.push(url.href);
      return route.abort();
    }
    return route.continue();
  });
  await page.goto("/");
  await expect(page.getByText("50 approved listings")).toBeVisible();
  const photo = page.locator("img.photo").first();
  await expect(photo).toHaveAttribute("src", /^\/listing-photos\/.+\.jpg$/);
  await expect.poll(() => photo.evaluate((image: HTMLImageElement) => image.naturalWidth)).toBeGreaterThan(0);
  const input = page.getByRole("textbox", { name: "Message" });
  await input.fill("Find me a furnished under $3500");
  await page.getByRole("button", { name: "Send message" }).click();
  await expect(page.getByLabel("Chat transcript")).toContainText("50 approved listings match");
  await input.fill("clementi");
  await page.getByRole("button", { name: "Send message" }).click();
  await expect(page.getByLabel("Chat transcript")).toContainText("27 approved listings match");
  await expect(page.getByRole("region", { name: "Property Workspace", exact: true }).getByRole("article")).toHaveCount(5);
  const sessionId = await page.evaluate(() => localStorage.getItem("rental-finder.session-id"));
  const matches = await request.get(`http://127.0.0.1:8000/api/listings?session_id=${sessionId}`);
  const shortlist = (await matches.json()).slice(0, 5) as Array<{ listing_id: string; title: string; contact_name: string }>;
  const policyBefore = await (await request.get(`http://127.0.0.1:8000/api/chat/sessions/${sessionId}`)).json();
  await page.getByRole("button", { name: "Run negotiation demo" }).click();
  const conversations = page.locator(".brokerConversation");
  await expect(conversations).toHaveCount(5);
  for (const listing of shortlist) {
    const conversation = page.getByRole("article", { name: `Conversation with ${listing.contact_name}`, exact: true });
    await expect(conversation).toContainText(listing.title);
    await expect(conversation.locator(".bubble.inbound").first()).toBeVisible({ timeout: 20000 });
  }
  await expect.poll(async () => {
    const snapshot = await (await request.get(`http://127.0.0.1:8000/api/negotiations/sessions/${sessionId}`)).json();
    return snapshot.conversations.every((s: { status: string }) => s.status !== "WAITING_FOR_REPLY");
  }, { timeout: 20000 }).toBe(true);
  const snapshot = await (await request.get(`http://127.0.0.1:8000/api/negotiations/sessions/${sessionId}`)).json();
  expect(snapshot.conversations.map((s: { listing_id: string }) => s.listing_id).sort()).toEqual(shortlist.map(s => s.listing_id).sort());
  expect(await (await request.get(`http://127.0.0.1:8000/api/chat/sessions/${sessionId}`)).json()).toEqual(policyBefore);
  const workspace = page.getByRole("region", { name: "Property Workspace", exact: true });
  for (const listing of shortlist) await expect(workspace).toContainText(listing.title);
  await page.reload();
  await expect(conversations).toHaveCount(5);
  for (const listing of shortlist) await expect(conversations.filter({ hasText: listing.title })).toHaveCount(1);
  // Resolve the actual shortlist's lease/date requests, rather than fixed sample agents.
  for (const session of snapshot.conversations) {
    if (session.status !== "USER_ESCALATION") continue;
    const conversation = page.getByRole("article", { name: `Conversation with ${session.broker_name}`, exact: true });
    const allow = conversation.getByRole("button", { name: /^Allow / }).first();
    await allow.click();
    await expect(conversation.locator(".negotiationStatus")).not.toContainText("WAITING FOR REPLY", { timeout: 20000 });
  }
  await input.fill("Jurong East under $3500");
  await page.getByRole("button", { name: "Send message" }).click();
  await expect(page.getByLabel("Chat transcript")).toContainText("Jurong");
  await expect(page.getByRole("button", { name: "Run negotiation demo" })).toBeEnabled();
  await page.getByRole("button", { name: "Run negotiation demo" }).click();
  const nextMatches = await (await request.get(`http://127.0.0.1:8000/api/listings?session_id=${sessionId}`)).json();
  await expect(conversations).toHaveCount(Math.min(5, nextMatches.length));
  for (const listing of nextMatches.slice(0, 5)) await expect(conversations.filter({ hasText: listing.title })).toHaveCount(1);
  await page.getByRole("button", { name: "Reset demo (demo only)" }).click();
  await expect(conversations).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Run negotiation demo" })).toBeDisabled();
  await expect(page.getByText("Find listings in chat first", { exact: false })).toBeVisible();
  expect(externalRequests).toEqual([]);
});


test("unavailable service explains recovery and retry restores listings", async ({ page, request }) => {
  await request.post("http://127.0.0.1:8000/api/simulator/reset");
  await page.route("**/api/imports/seed", route => route.fulfill({ status: 503, body: "Unavailable" }));
  await page.goto("/");
  await expect(page.locator(".connectionBanner")).toContainText("The demo service is not responding");
  await expect(page.getByRole("textbox", { name: "Message" })).toBeDisabled();
  await expect(page.getByRole("button", { name: "Run negotiation demo" })).toBeDisabled();
  await page.unroute("**/api/imports/seed");
  await page.getByRole("button", { name: "Retry connection" }).click();
  await expect(page.getByText("50 approved listings")).toBeVisible();
  await expect(page.getByRole("textbox", { name: "Message" })).toBeEnabled();
  await expect(page.getByRole("button", { name: "Run negotiation demo" })).toBeDisabled();
});
