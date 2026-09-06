import { expect, Page, test } from "@playwright/test";

const listings = [
  listingFixture("CSV_001", 1, "Clementi Common Room", 92, "Information complete"),
  listingFixture("CSV_002", 2, "West Coast Common Room", 87, "Waiting for reply")
];

test.beforeEach(async ({ page }) => {
  await mockBackend(page);
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Property Workspace" })).toBeVisible();
  await expect(page.getByRole("article")).toHaveCount(2);
});

test.describe("desktop layout and accessible controls", () => {
  test.use({ viewport: { width: 1280, height: 900 } });

  test("keeps an exact 50/50 split without horizontal overflow", async ({ page }) => {
    const { chatBox, workspaceBox } = await panelBoxes(page);

    expect(Math.abs(chatBox.width - workspaceBox.width)).toBeLessThanOrEqual(1);
    expect(Math.abs(chatBox.y - workspaceBox.y)).toBeLessThanOrEqual(1);
    expect(Math.abs(chatBox.x + chatBox.width - workspaceBox.x)).toBeLessThanOrEqual(1);
    await expectNoDocumentOverflow(page);
  });

  test("exposes named card, progress, icon, and filter controls", async ({ page }) => {
    const detailsButton = page.getByRole("button", { name: "View details for Clementi Common Room" });
    await expect(detailsButton).toHaveAttribute("aria-expanded", "true");
    const detailId = await detailsButton.getAttribute("aria-controls");
    expect(detailId).toBeTruthy();
    await expect(page.locator(`#${detailId}`)).toBeVisible();

    const progress = page.getByRole("progressbar", { name: "Facts confirmed for Clementi Common Room" });
    await expect(progress).toHaveAttribute("aria-valuemin", "0");
    await expect(progress).toHaveAttribute("aria-valuemax", "8");
    await expect(progress).toHaveAttribute("aria-valuenow", "8");
    await expect(progress).toHaveAttribute("aria-valuetext", "8 of 8 facts confirmed");

    await expect(page.getByRole("button", { name: "Send message" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Open listing for Clementi Common Room in a new tab" })).toBeVisible();
    await expect(page.getByRole("button", { name: "All", pressed: true })).toBeVisible();

    for (const tab of await page.getByRole("tab").all()) {
      const panelId = await tab.getAttribute("aria-controls");
      expect(panelId).toBeTruthy();
      await expect(page.locator(`[id="${panelId}"]`)).toHaveCount(1);
    }
  });

  test("supports keyboard card selection and tab navigation", async ({ page }) => {
    const secondDetails = page.getByRole("button", { name: "View details for West Coast Common Room" });
    await secondDetails.focus();
    await page.keyboard.press("Space");
    await expect(secondDetails).toHaveAttribute("aria-expanded", "true");
    await expect(page.getByRole("button", { name: "View details for Clementi Common Room" })).toHaveAttribute("aria-expanded", "false");

    const livingTab = page.getByRole("tab", { name: "Living Conditions" });
    const whatsappTab = page.getByRole("tab", { name: "Messages" });
    const timelineTab = page.getByRole("tab", { name: "Contact Timeline" });
    await expect(livingTab).toHaveAttribute("aria-selected", "true");

    await livingTab.focus();
    await page.keyboard.press("ArrowRight");
    await expect(whatsappTab).toBeFocused();
    await expect(whatsappTab).toHaveAttribute("aria-selected", "true");
    await expect(page.getByRole("tabpanel", { name: "Messages" })).toBeVisible();

    await page.keyboard.press("End");
    await expect(timelineTab).toBeFocused();
    await expect(timelineTab).toHaveAttribute("aria-selected", "true");
    await page.keyboard.press("Home");
    await expect(livingTab).toBeFocused();
  });

  test("distinguishes fact quality and opens the supporting source message", async ({ page }) => {
    await page.route("**/api/listings/CSV_002/facts", route => route.fulfill({ json: [
      {
        fact_id: "FACT_UTILITY",
        listing_id: "CSV_002",
        field: "UTILITY_FEE",
        value: "Separate, amount unclear",
        normalized_value: null,
        source_type: "BROKER_MESSAGE",
        source_message_id: "MSG_UTILITY",
        confidence: 0.62,
        verified_at: "2026-08-30T02:00:00Z",
        needs_follow_up: true,
        auto_follow_up_pending: false
      },
      {
        fact_id: "FACT_VISITORS",
        listing_id: "CSV_002",
        field: "VISITORS_ALLOWED",
        value: null,
        normalized_value: null,
        source_type: "BROKER_MESSAGE",
        source_message_id: "MSG_UTILITY",
        confidence: 0.3,
        verified_at: "2026-08-30T02:00:00Z",
        needs_follow_up: true,
        auto_follow_up_pending: false
      }
    ] }));
    await page.route("**/api/listings/CSV_002/conversation", route => route.fulfill({ json: [
      {
        message_id: "MSG_UTILITY",
        sender: "Contact",
        direction: "inbound",
        body: "Utilities are separate, but I need to check the amount.",
        message_type: "REPLY",
        created_at: "2026-08-30T02:00:00Z",
        channel: "SIMULATOR",
        source_fact_ids: ["FACT_UTILITY", "FACT_VISITORS"]
      }
    ] }));

    await page.getByRole("button", { name: "View details for West Coast Common Room" }).click();
    await expect(page.getByText("Ambiguous", { exact: true })).toBeVisible();
    await expect(page.getByText("Missing", { exact: true })).toBeVisible();
    await expect(page.getByText("Low (62%)", { exact: true })).toBeVisible();
    await page.getByRole("button", { name: "View source reply" }).first().click();
    await expect(page.getByRole("tab", { name: "Contact Timeline" })).toHaveAttribute("aria-selected", "true");
    await expect(page.getByText("Source evidence for the selected fact")).toBeVisible();
    await expect(page.getByText("Utilities are separate, but I need to check the amount.")).toBeVisible();
  });

  test("keeps saved data visible when realtime updates disconnect", async ({ page }) => {
    await page.route("**/api/events/stream", route => route.abort("connectionrefused"));
    await page.reload();

    await expect(page.getByRole("heading", { name: "Property Workspace" })).toBeVisible();
    await expect(page.getByText("Restoring live updates")).toBeVisible();
    await expect(page.getByRole("button", { name: "Reconnect now" })).toBeVisible();
    await expect(page.getByRole("article")).toHaveCount(2);
  });
});

test.describe("mobile layout", () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test("stacks panels and keeps controls within the viewport", async ({ page }) => {
    const { chatBox, workspaceBox } = await panelBoxes(page);

    expect(Math.abs(chatBox.x - workspaceBox.x)).toBeLessThanOrEqual(1);
    expect(workspaceBox.y).toBeGreaterThanOrEqual(chatBox.y + chatBox.height - 1);
    expect(chatBox.width).toBeLessThanOrEqual(390);
    expect(workspaceBox.width).toBeLessThanOrEqual(390);
    await expectNoDocumentOverflow(page);

    const controls = page.locator(".outreachControls button");
    for (let index = 0; index < await controls.count(); index += 1) {
      const box = await controls.nth(index).boundingBox();
      expect(box).not.toBeNull();
      expect(box!.x).toBeGreaterThanOrEqual(0);
      expect(box!.x + box!.width).toBeLessThanOrEqual(390);
    }
  });
});

async function expectNoDocumentOverflow(page: Page) {
  const dimensions = await page.evaluate(() => ({
    clientWidth: document.documentElement.clientWidth,
    scrollWidth: document.documentElement.scrollWidth
  }));
  expect(dimensions.scrollWidth).toBeLessThanOrEqual(dimensions.clientWidth);
}

async function panelBoxes(page: Page) {
  return page.evaluate(() => {
    const chat = document.querySelector(".chatPanel");
    const workspace = document.querySelector(".workspace");
    if (!chat || !workspace) throw new Error("Demo panels were not rendered");

    const chatRect = chat.getBoundingClientRect();
    const workspaceRect = workspace.getBoundingClientRect();
    return {
      chatBox: {
        x: chatRect.x,
        y: chatRect.y,
        width: chatRect.width,
        height: chatRect.height
      },
      workspaceBox: {
        x: workspaceRect.x,
        y: workspaceRect.y,
        width: workspaceRect.width,
        height: workspaceRect.height
      }
    };
  });
}

async function mockBackend(page: Page) {
  await page.route("**/api/**", async (route) => {
    const requestUrl = new URL(route.request().url());
    const { pathname } = requestUrl;

    if (pathname === "/api/imports/seed") {
      await route.fulfill({
        json: {
          status: "ready",
          import_id: "IMPORT_TEST",
          row_count: 2,
          valid_row_count: 2,
          invalid_row_count: 0,
          listing_count: 2,
          contact_count: 2,
          consent_count: 2,
          consents_attached: true,
          validation_errors: []
        }
      });
      return;
    }

    if (pathname === "/api/listings") {
      await route.fulfill({ json: listings });
      return;
    }

    if (/^\/api\/listings\/[^/]+\/facts$/.test(pathname)) {
      await route.fulfill({ json: [] });
      return;
    }

    if (/^\/api\/listings\/[^/]+\/conversation$/.test(pathname)) {
      await route.fulfill({ json: [] });
      return;
    }

    if (pathname === "/api/events/stream") {
      await route.fulfill({
        contentType: "text/event-stream",
        body: "event: READY\ndata: {\"status\":\"connected\"}\n\n"
      });
      return;
    }

    await route.fulfill({ status: 404, json: { detail: "Not found in UI test" } });
  });
}

function listingFixture(listingId: string, rank: number, title: string, score: number, statusLabel: string) {
  return {
    rank,
    listing_id: listingId,
    title,
    source_url: `https://example.com/listings/${listingId.toLowerCase()}`,
    photo: null,
    monthly_rent: 1250 + (rank - 1) * 100,
    currency: "SGD",
    deposit_amount: 1250,
    deposit_basis: "1 month",
    address: "Clementi, Singapore",
    nearest_mrt: "Clementi MRT",
    mrt_minutes: 8,
    room_type: "Common room",
    bathrooms: 1,
    cooking: "Allowed",
    visitors: "Allowed",
    utility: "S$80/month",
    laundry: "2 times/week",
    fridge: "1 shelf",
    shared_bathroom: "Shared by 2 people",
    photos_status: "Additional photo available",
    contact_name: "Owner contact",
    answer_progress: 8,
    answer_total: 8,
    last_updated: "2026-08-30T00:00:00Z",
    status_label: statusLabel,
    filter_tags: ["Matches", statusLabel],
    score,
    reasons: ["Matches the approved requirements"]
  };
}
