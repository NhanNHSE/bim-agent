import { expect, test, type Page } from "@playwright/test";

// Kéo thả trên mặt bằng ở chế độ chuyên sâu: máy chủ thật, chuột thật, không gọi AI.
async function keo(page: Page, tu: [number, number], den: [number, number], giua?: () => Promise<unknown>) {
  await page.mouse.move(...tu);
  await page.mouse.down();
  await page.mouse.move((tu[0] + den[0]) / 2, (tu[1] + den[1]) / 2, { steps: 4 });
  await page.mouse.move(...den, { steps: 4 });
  await giua?.();
  await page.mouse.up();
}

test("kéo tường, kéo cửa, hoàn tác, tường khoá có lý do", async ({ page }) => {
  test.setTimeout(120_000);
  const loi: string[] = [];
  page.on("console", (m) => m.type() === "error" && loi.push(m.text()));
  page.on("pageerror", (e) => loi.push(e.message));
  await page.goto("/");
  await page.getByRole("region", { name: "Bắt đầu từ bản có sẵn" }).getByRole("button", { name: /Biệt thự tân cổ điển/ }).click();
  await expect(page.getByRole("heading", { name: "Đã dựng xong" })).toBeVisible({ timeout: 90_000 });
  await page.getByRole("link", { name: /Chế độ chuyên sâu đang tắt/ }).click();

  const mb = page.getByRole("region", { name: /^Mặt bằng tầng 1/ });
  const nhap = page.getByRole("region", { name: /^Thay đổi chưa dựng/ });
  const hoanTac = mb.getByRole("button", { name: "Hoàn tác" });
  await expect(hoanTac).toBeDisabled();
  await mb.scrollIntoViewIfNeeded();
  await page.screenshot({ path: "e2e/anh/man-5-mat-bang.png", fullPage: true });

  // tường ngăn: kéo thì phòng hai bên đổi cỡ, thả tay thì lưu một bước
  const tuong = mb.getByRole("slider", { name: "Tường giữa Phòng ăn và Bếp" });
  const o = (await tuong.boundingBox())!;
  const v = Number(await tuong.getAttribute("aria-valuenow"));
  const tam: [number, number] = [o.x + o.width / 2, o.y + o.height * 0.3];
  await keo(page, tam, [tam[0] + 12, tam[1]], async () => {
    await expect(mb.getByRole("status")).toContainText("Dời sang phải");
    await page.screenshot({ path: "e2e/anh/man-5-keo-tuong.png", fullPage: true });
  });
  await expect(nhap.getByRole("listitem").filter({ hasText: /^Bếp/ })).toBeVisible();
  expect(Number(await tuong.getAttribute("aria-valuenow"))).toBeGreaterThan(v);
  await hoanTac.click();
  await expect(nhap).toHaveCount(0);
  await expect(tuong).toHaveAttribute("aria-valuenow", String(v));

  // cửa sổ: trượt dọc tường; Ctrl+Z trả về chỗ cũ
  const cua = mb.locator("[data-cua=W1-bep-2]");
  const c = (await cua.boundingBox())!;
  const doc = c.height > c.width;
  const cx: [number, number] = [c.x + c.width / 2, c.y + c.height / 2];
  await keo(page, cx, doc ? [cx[0], cx[1] + 22] : [cx[0] - 22, cx[1]]);
  await expect(nhap.getByRole("listitem").filter({ hasText: /W1-bep-2/ })).toBeVisible();
  await expect(page.locator("#ten-muc")).toHaveText("Cửa sổ W1-bep-2");
  await page.screenshot({ path: "e2e/anh/man-5-keo-cua.png", fullPage: true });
  await page.keyboard.press("Control+z");
  await expect(nhap).toHaveCount(0);

  // bàn phím: mũi tên rồi Enter; Esc thì thôi
  await tuong.focus();
  await page.keyboard.press("ArrowRight");
  await page.keyboard.press("Escape");
  await expect(tuong).toHaveAttribute("aria-valuenow", String(v));
  await page.keyboard.press("ArrowRight");
  await page.keyboard.press("Enter");
  await expect(nhap).toBeVisible();
  await hoanTac.click();
  await expect(nhap).toHaveCount(0);

  // tường buồng thang: không kéo được, nói lý do
  const thang = mb.getByRole("slider", { name: /Sảnh cầu thang/ }).first();
  const th = (await thang.boundingBox())!;
  await page.mouse.click(th.x + th.width / 2, th.y + th.height / 2);
  await expect(mb.getByRole("status")).toContainText("phải thẳng hàng giữa các tầng");
  expect(loi).toEqual([]);
});
