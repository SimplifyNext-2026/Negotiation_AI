import { expect, test } from "@playwright/test";

test("canonical judging flow is identical after two clean resets, with external traffic blocked", async ({ page, context, request }) => {
  test.setTimeout(120_000);
  const external: string[] = [];
  await context.route("**/*", route => {
    const url = new URL(route.request().url());
    if (!["127.0.0.1", "localhost"].includes(url.hostname)) {
      external.push(url.origin);
      return route.abort();
    }
    return route.continue();
  });
  await page.addInitScript(() => {
    const Native = window.EventSource;
    (window as any).observedEvents = [];
    window.EventSource = class extends Native {
      constructor(url: string | URL, options?: EventSourceInit) {
        super(url, options);
        for (const type of ["MESSAGE_SENT", "MESSAGE_RECEIVED", "FACT_EXTRACTED", "FOLLOW_UP_REQUIRED", "NEGOTIATION_UPDATED", "AGENT_ACTIVITY"]) {
          this.addEventListener(type, () => (window as any).observedEvents.push(type));
        }
      }
    };
  });
  const summaries: unknown[] = [];
  for (const run of [1, 2]) {
    expect((await request.post("http://127.0.0.1:8000/api/simulator/reset")).ok()).toBeTruthy();
    await page.goto("/");
    await expect(page.getByText("50 approved listings")).toBeVisible();
    await page.getByRole("button", { name: "Reset demo (demo only)" }).click();
    await expect(page.locator(".resetNotice")).toContainText("Demo reset complete");
    const initial = await (await request.get("http://127.0.0.1:8000/api/simulator/status")).json();
    expect(initial.pending_replies).toBe(0);
    expect(initial.conversations).toBe(0);
    expect(initial.deals).toBe(0);
    await expect(page.locator(".realtimeStatus")).toHaveText("Live");
    const input = page.getByRole("textbox", { name: "Message" });
    await input.fill("Find rooms near Clementi above S$1,000");
    await page.getByRole("button", { name: "Send message" }).click();
    await expect(page.getByLabel("Chat transcript")).toContainText("What is your upper budget?");
    await input.fill("S$1,400");
    await page.getByRole("button", { name: "Send message" }).click();
    await expect(page.getByLabel("Chat transcript")).toContainText("approved listings match");
    await page.getByRole("button", { name: "View details for Clementi Common Room", exact: true }).click();
    const detail = page.getByRole("region", { name: "Details for Clementi Common Room", exact: true });
    await page.getByRole("button", { name: "Contact selected", exact: true }).click();
    // No manual demo fixture and no page reload: the worker must deliver the reply.
    await expect(detail.locator("tr").filter({ hasText: "Cooking" })).toContainText("Confirmed", { timeout: 15000 });
    await detail.getByRole("tab", { name: "Contact Timeline" }).click();
    await expect(detail.locator(".contactTimeline > li")).toHaveCount(2);
    await expect(detail).toContainText("Facts extracted");
    const facts = await (await request.get("http://127.0.0.1:8000/api/listings/CSV_001/facts")).json();
    const thread = await (await request.get("http://127.0.0.1:8000/api/listings/CSV_001/conversation")).json();
    expect(thread.map((m: any) => m.direction)).toEqual(["outbound", "inbound"]);
    expect(facts.every((f: any) => thread.some((m: any) => m.message_id === f.source_message_id))).toBe(true);
    // A separate selected listing supplies the canonical ambiguous visitor fact.
    const sessionId = await page.evaluate(() => localStorage.getItem("rental-finder.session-id"));
    await page.getByRole("button", { name: "View details for Clementi New Town Room", exact: true }).click();
    await page.getByRole("button", { name: "Contact selected", exact: true }).click();
    await expect.poll(async () => {
      const items = await (await request.get("http://127.0.0.1:8000/api/listings/CSV_003/facts")).json();
      return items.some((f: any) => f.needs_follow_up);
    }).toBe(true);
    await page.getByRole("button", { name: "All", exact: true }).click();
    await expect(page.getByRole("button", { name: "Prepare follow-up", exact: true })).toBeVisible();
    const refreshedFacts = page.waitForResponse(response => response.url().includes("/api/listings/CSV_003/facts"));
    await page.getByRole("button", { name: "Prepare follow-up", exact: true }).click();
    await refreshedFacts;
    await expect(page.locator(".table tr").filter({ hasText: "Visitors" })).toContainText("Follow-up required");
    await expect(page.locator(".followUpPanel pre")).toBeVisible();
    await page.getByRole("button", { name: "Run negotiation demo", exact: true }).click();
    const read = async () => (await request.get(`http://127.0.0.1:8000/api/negotiations/sessions/${sessionId}`)).json();
    await expect(page.locator(".brokerConversation")).toHaveCount(5);
    let approvals = 0;
    for (let phase = 0; phase < 6; phase++) {
      await expect.poll(async () => (await read()).conversations.every((s: any) => !["ACTIVE", "WAITING_FOR_REPLY"].includes(s.status)), { timeout: 15000 }).toBe(true);
      const state = await read();
      if (state.comparison.complete) break;
      for (const session of state.conversations.filter((s: any) => s.status === "USER_ESCALATION")) {
        approvals++;
        const conversation = page.getByRole("article", { name: `Conversation with ${session.broker_name}`, exact: true });
        const allow = conversation.getByRole("button", { name: /^Allow / }).first();
        if (await allow.count()) await allow.click();
        else await conversation.getByRole("button", { name: "Reject condition" }).click();
      }
    }
    const comparison = page.getByRole("region", { name: "Final listing comparison", exact: true });
    await expect(comparison).toBeVisible();
    const state = await read();
    expect(state.comparison.complete).toBe(true);
    expect(approvals).toBeGreaterThan(0);
    await expect(comparison.locator("tbody tr")).toHaveCount(state.conversations.length);
    const eventTypes = await page.evaluate(() => [...new Set((window as any).observedEvents)].sort());
    expect(eventTypes).toEqual(expect.arrayContaining(["MESSAGE_SENT", "MESSAGE_RECEIVED", "FACT_EXTRACTED", "FOLLOW_UP_REQUIRED", "NEGOTIATION_UPDATED", "AGENT_ACTIVITY"]));
    const summary = {
      clarification: true, timelineMessages: thread.length, followUp: true, approvals,
      factFields: facts.map((f: any) => f.field).sort(),
      negotiations: state.conversations.map((s: any) => ({ listing: s.listing_id, status: s.status, rounds: s.rounds })).sort((a: any, b: any) => a.listing.localeCompare(b.listing)),
      comparison: await comparison.locator("tbody").innerText(),
      eventTypes,
    };
    summaries.push(summary);
    const { comparison: comparisonText, ...sanitized } = summary;
    console.log("Canonical run " + run + ": " + JSON.stringify(sanitized));
  }
  expect(summaries[1]).toEqual(summaries[0]);
  expect(external).toEqual([]);
});
