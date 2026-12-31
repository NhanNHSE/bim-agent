import { expect, test } from "@playwright/test";

test("màn 1 mở được, không lỗi console, mô tả mẫu điền vào ô", async ({ page }) => {
  const loi: string[] = [];
  page.on("console", (m) => m.type() === "error" && loi.push(m.text()));
  page.on("pageerror", (e) => loi.push(e.message));

  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Mô tả công trình bạn muốn xây");
  await expect(page.getByText("Chưa có dự án nào")).toBeVisible();
  await expect(page.getByLabel("Tỉnh/thành")).toHaveCount(0); // quyết định 27: ẩn tới khi có thật

  const batDau = page.getByRole("button", { name: "Bắt đầu thiết kế" });
  await expect(batDau).toBeDisabled();
  await page.getByRole("form", { name: "Nhập mô tả" }).getByRole("button", { name: /Biệt thự/ }).click();
  await expect(page.getByLabel("Mô tả công trình")).toHaveValue(/mái Thái/i);
  await expect(batDau).toBeEnabled();

  await page.screenshot({ path: "e2e/anh/man-1.png", fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({ path: "e2e/anh/man-1-dien-thoai.png", fullPage: true });

  await page.goto("/khong-co-trang-nay");
  await expect(page.getByRole("heading", { name: "Không có trang này" })).toBeVisible();
  expect(loi).toEqual([]);
});
