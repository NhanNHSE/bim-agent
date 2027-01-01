import { expect, test, type Locator, type Page } from "@playwright/test";
import { collectConsoleErrors } from "./helpers";

// Dời khối nhà ngay trên hình khu đất: máy chủ thật, chuột thật, không gọi AI.
async function dragBy(page: Page, handle: Locator, dx: number, dy: number, midway?: () => Promise<unknown>) {
  const box = (await handle.boundingBox())!;
  const [x, y] = [box.x + box.width / 2, box.y + box.height / 2];
  await page.mouse.move(x, y);
  await page.mouse.down();
  await page.mouse.move(x + dx / 2, y + dy / 2, { steps: 4 });
  await page.mouse.move(x + dx, y + dy, { steps: 4 });
  await midway?.();
  await page.mouse.up();
}

test("kéo riêng một khối dọc khối bên cạnh, kéo cả nhà, gõ số, phím mũi tên; hoàn tác", async ({ page }) => {
  test.setTimeout(150_000);
  const errors = collectConsoleErrors(page);
  await page.goto("/");
  const readyMade = page.getByRole("region", { name: "Bắt đầu từ bản có sẵn" });
  await readyMade.getByRole("button", { name: /Trường/ }).click();
  await expect(page.getByRole("heading", { name: "Đã dựng xong" })).toBeVisible({ timeout: 90_000 });
  await page.getByRole("link", { name: /Chế độ chuyên sâu đang tắt/ }).click();
  await expect(page.getByRole("region", { name: /^Mặt bằng tầng 1/ })).toBeVisible();
  await page.goto(`${page.url().split("?")[0]}?chon=K-B`);

  const panel = page.getByRole("region", { name: "Khối K-B" });
  const draft = page.getByRole("region", { name: /^Thay đổi chưa dựng/ });
  const status = panel.locator(".trang-thai-keo");
  const x = panel.getByLabel(/^Cách mép trái khu đất/);
  const y = panel.getByLabel(/^Cách mép đường/);
  const undo = async () => {
    await page.locator("h1, h2").first().click(); // ra khỏi ô nhập để Ctrl+Z là của bản nháp
    await page.keyboard.press("Control+z");
    await expect(draft).toHaveCount(0);
  };
  const [x0, y0] = [await x.inputValue(), await y.inputValue()];

  // riêng khối: chỉ trượt dọc dãy chính, mọi phòng và cửa đi theo, cửa bị che thì báo
  const wing = panel.getByRole("button", { name: "Dời khối K-B" });
  await expect(status).toContainText("một mình nó chỉ dời được sang trái, sang phải");
  await page.screenshot({ path: "e2e/screenshots/man-5-doi-khoi.png", fullPage: true });
  await dragBy(page, wing, -60, 25, async () => {
    await expect(status).toContainText(/^Dời sang trái .* m\. Cách đường/);
    await page.screenshot({ path: "e2e/screenshots/man-5-dang-doi-khoi.png", fullPage: true });
  });
  await expect(draft.getByText(/^Dời khối K-B cùng mọi thứ trong đó sang trái/)).toBeVisible();
  expect(await x.inputValue()).not.toBe(x0);
  expect(await y.inputValue()).toBe(y0);
  await page.screenshot({ path: "e2e/screenshots/man-5-da-doi-khoi.png", fullPage: true });
  await undo();
  await expect(x).toHaveValue(x0);

  // gõ số không được thì ô nói lý do; cả nhà thì dời được hai chiều
  await y.fill("3");
  await y.press("Enter");
  await expect(panel.getByText(/Muốn dời hướng khác thì chọn Cả nhà/).first()).toBeVisible();
  await y.press("Escape");
  await panel.getByRole("button", { name: "Cả nhà", exact: true }).click();
  await y.fill("12");
  await y.press("Enter");
  await expect(draft.getByText("Dời các khối K-A, K-B cùng mọi thứ trong đó về phía đường 5 m")).toBeVisible();
  await expect(draft.getByRole("listitem")).toHaveCount(1);
  await expect(page.getByText("không phát sinh vấn đề mới")).toBeVisible();
  await undo();

  // phím mũi tên: mỗi lần 5 cm, Enter thì lưu, Esc thì thôi
  const house = panel.getByRole("button", { name: "Dời cả nhà" });
  await house.focus();
  for (let n = 0; n < 4; n++) await page.keyboard.press("ArrowLeft");
  await expect(status).toContainText("Dời sang trái 0,2 m.");
  await page.keyboard.press("Escape");
  await expect(draft).toHaveCount(0);
  for (let n = 0; n < 2; n++) await page.keyboard.press("ArrowUp");
  await page.keyboard.press("Enter");
  await expect(draft.getByText(/ra phía sau 0,1 m$/)).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  await panel.locator(".minh-hoa").scrollIntoViewIfNeeded();
  await page.screenshot({ path: "e2e/screenshots/man-5-doi-khoi-dien-thoai.png" });
  expect(errors).toEqual([]);
});
