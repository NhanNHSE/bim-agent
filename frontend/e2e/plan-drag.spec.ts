import { expect, test, type Page } from "@playwright/test";
import { collectConsoleErrors } from "./helpers";

// Kéo thả trên mặt bằng ở chế độ chuyên sâu: máy chủ thật, chuột thật, không gọi AI.
async function drag(page: Page, from: [number, number], to: [number, number], midway?: () => Promise<unknown>) {
  await page.mouse.move(...from);
  await page.mouse.down();
  await page.mouse.move((from[0] + to[0]) / 2, (from[1] + to[1]) / 2, { steps: 4 });
  await page.mouse.move(...to, { steps: 4 });
  await midway?.();
  await page.mouse.up();
}

test("kéo tường ngăn, tường ngoài, cửa, cột; hoàn tác; tường khoá có lý do", async ({ page }) => {
  test.setTimeout(150_000);
  const errors = collectConsoleErrors(page);
  await page.goto("/");
  const readyMade = page.getByRole("region", { name: "Bắt đầu từ bản có sẵn" });
  await readyMade.getByRole("button", { name: /Biệt thự tân cổ điển/ }).click();
  await expect(page.getByRole("heading", { name: "Đã dựng xong" })).toBeVisible({ timeout: 90_000 });
  await page.getByRole("link", { name: /Chế độ chuyên sâu đang tắt/ }).click();

  const plan = page.getByRole("region", { name: /^Mặt bằng tầng 1/ });
  const draft = page.getByRole("region", { name: /^Thay đổi chưa dựng/ });
  const undo = plan.getByRole("button", { name: "Hoàn tác" });
  await expect(undo).toBeDisabled();
  await plan.scrollIntoViewIfNeeded();
  await page.screenshot({ path: "e2e/screenshots/man-5-mat-bang.png", fullPage: true });

  // tường ngăn: kéo thì phòng hai bên đổi cỡ, thả tay thì lưu một bước
  const wall = plan.getByRole("slider", { name: "Tường giữa Phòng ăn và Bếp" });
  const wallBox = (await wall.boundingBox())!;
  const initialPosition = Number(await wall.getAttribute("aria-valuenow"));
  const grip: [number, number] = [wallBox.x + wallBox.width / 2, wallBox.y + wallBox.height * 0.3];
  await drag(page, grip, [grip[0] + 12, grip[1]], async () => {
    await expect(plan.getByRole("status")).toContainText("Dời sang phải");
    await page.screenshot({ path: "e2e/screenshots/man-5-keo-tuong.png", fullPage: true });
  });
  await expect(draft.getByRole("listitem").filter({ hasText: /^Bếp/ })).toBeVisible();
  expect(Number(await wall.getAttribute("aria-valuenow"))).toBeGreaterThan(initialPosition);
  await undo.click();
  await expect(draft).toHaveCount(0);
  await expect(wall).toHaveAttribute("aria-valuenow", String(initialPosition));

  // cửa sổ: trượt dọc tường; Ctrl+Z trả về chỗ cũ
  const door = plan.locator("[data-cua=W1-bep-2]");
  const doorBox = (await door.boundingBox())!;
  const vertical = doorBox.height > doorBox.width;
  const doorCenter: [number, number] = [doorBox.x + doorBox.width / 2, doorBox.y + doorBox.height / 2];
  await drag(page, doorCenter, vertical ? [doorCenter[0], doorCenter[1] + 22] : [doorCenter[0] - 22, doorCenter[1]]);
  await expect(draft.getByRole("listitem").filter({ hasText: /W1-bep-2/ })).toBeVisible();
  await expect(page.locator("#ten-muc")).toHaveText("Cửa sổ W1-bep-2");
  await page.screenshot({ path: "e2e/screenshots/man-5-keo-cua.png", fullPage: true });
  await page.keyboard.press("Control+z");
  await expect(draft).toHaveCount(0);

  // tường ngoài: nới ra thì khối nhà, phòng mọi tầng, mái đi theo trong cùng một bước lưu
  const outer = plan.getByRole("slider", { name: "Tường ngoài phía sau: Sảnh cầu thang, Phòng ăn, Kho, Bếp" });
  const outerBox = (await outer.boundingBox())!;
  const outerPosition = Number(await outer.getAttribute("aria-valuenow"));
  const outerGrip: [number, number] = [outerBox.x + outerBox.width * 0.45, outerBox.y + outerBox.height / 2];
  const drawing = plan.getByRole("group", { name: /^Mặt bằng tầng 1/ });
  const frame = await drawing.getAttribute("viewBox");
  await drag(page, outerGrip, [outerGrip[0], outerGrip[1] - 28], async () => {
    await expect(plan.getByRole("status")).toContainText(/Nới ra .* sàn thêm .* Đi theo: 3 tầng, 2 mái/);
    await expect(drawing).toHaveAttribute("viewBox", frame!); // hình đứng yên trong lúc kéo, tường theo đúng tay
    expect(Math.abs((await outer.boundingBox())!.y - (outerBox.y - 28))).toBeLessThan(3);
    await page.screenshot({ path: "e2e/screenshots/man-5-keo-tuong-ngoai.png", fullPage: true });
  });
  // lưới cột chia lại theo nhà mới: cửa đè lên cột được máy dời, không để lại lỗi
  await expect(plan.getByRole("status")).toContainText(/Đã dời \d+ cửa để né cột trong tường/);
  await expect(page.getByText("không phát sinh vấn đề mới")).toBeVisible();
  await expect(draft.getByRole("listitem").filter({ hasText: /^Bếp/ })).toBeVisible();
  await page.screenshot({ path: "e2e/screenshots/man-5-tha-tuong-ngoai.png", fullPage: true });
  expect(Number(await outer.getAttribute("aria-valuenow"))).toBeGreaterThan(outerPosition);
  await undo.click();
  await expect(draft).toHaveCount(0);
  await expect(outer).toHaveAttribute("aria-valuenow", String(outerPosition));

  // cột hiên: kéo được hai chiều, không ra khỏi hiên
  const column = plan.locator("[data-cot=C2]");
  const columnBox = (await column.boundingBox())!;
  const columnCenter: [number, number] = [columnBox.x + columnBox.width / 2, columnBox.y + columnBox.height / 2];
  await drag(page, columnCenter, [columnCenter[0] + 16, columnCenter[1]], async () => {
    await page.screenshot({ path: "e2e/screenshots/man-5-keo-cot.png", fullPage: true });
  });
  await expect(draft.getByRole("listitem").filter({ hasText: /C2/ })).toBeVisible();
  await undo.click();
  await expect(draft).toHaveCount(0);

  // bàn phím: mũi tên rồi Enter; Esc thì thôi
  await wall.focus();
  await page.keyboard.press("ArrowRight");
  await page.keyboard.press("Escape");
  await expect(wall).toHaveAttribute("aria-valuenow", String(initialPosition));
  await page.keyboard.press("ArrowRight");
  await page.keyboard.press("Enter");
  await expect(draft).toBeVisible();
  await undo.click();
  await expect(draft).toHaveCount(0);

  // tường buồng thang: không kéo được, nói lý do
  const stairWall = plan.getByRole("slider", { name: "Tường giữa Sảnh cầu thang và Phòng ăn" });
  const stairBox = (await stairWall.boundingBox())!;
  await page.mouse.click(stairBox.x + stairBox.width / 2, stairBox.y + stairBox.height / 2);
  await expect(plan.getByRole("status")).toContainText("phải thẳng hàng giữa các tầng");
  expect(errors).toEqual([]);
});
