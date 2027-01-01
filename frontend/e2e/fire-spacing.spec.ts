import { expect, test } from "@playwright/test";
import { collectConsoleErrors } from "./helpers";

// Khoảng cách chống cháy giữa các nhà: máy gợi ý chỗ đủ xa, tự tay dời lại gần thì báo. Máy chủ thật, không gọi AI.
test("nhà xe cạnh trường học: chỗ gợi ý đạt, dời sát dãy nhà thì báo lỗi kèm khoảng cách cần có", async ({ page }) => {
  test.setTimeout(150_000);
  const errors = collectConsoleErrors(page);
  await page.goto("/");
  await page.getByRole("region", { name: "Bắt đầu từ bản có sẵn" }).getByRole("button", { name: /Trường/ }).click();
  await expect(page.getByRole("heading", { name: "Đã dựng xong" })).toBeVisible({ timeout: 90_000 });
  await page.getByRole("link", { name: "Báo cáo kiểm tra" }).click();
  await expect(page.getByText(/Đã kiểm: .*khoảng cách chống cháy lan giữa các nhà trên cùng khu đất/)).toBeVisible();
  await page.screenshot({ path: "e2e/screenshots/man-3-bao-cao-truong.png", fullPage: true });
  await page.getByRole("link", { name: /Chế độ chuyên sâu đang tắt/ }).click();
  await expect(page.getByRole("region", { name: /^Mặt bằng tầng 1/ })).toBeVisible();

  await page.goto(`${page.url().split("?")[0]}?chon=_khu_dat`);
  const lot = page.getByRole("region", { name: "Khu đất" });
  await lot.getByRole("button", { name: "Thêm nhà xe" }).click();
  await expect(lot.getByText(/Đặt nhà xe ở đâu/)).toBeVisible();
  await page.screenshot({ path: "e2e/screenshots/man-5-hoi-nha-xe-truong.png", fullPage: true });
  await lot.getByRole("button", { name: /^Phía/ }).first().click();
  const shed = page.getByRole("region", { name: "Khối NXE1" });
  const clean = page.getByText("không phát sinh vấn đề mới");
  await expect(clean).toBeVisible();

  // dãy học phía sau bắt đầu ở 34 m, nhà xe sâu 5 m: đặt ở 27 m thì chỉ cách 2 m
  const fromStreet = shed.getByLabel(/^Cách mép đường/);
  await fromStreet.fill("27");
  await fromStreet.press("Enter");
  const warning = page.getByText(/nhà để xe \(NXE1\).* cách nhau 2 m, gần quá nên lửa dễ lan sang: cần 10 m/);
  await expect(warning).toBeVisible();
  await page.screenshot({ path: "e2e/screenshots/man-5-nha-xe-qua-gan.png", fullPage: true });
  await fromStreet.fill("22,9");
  await fromStreet.press("Enter");
  await expect(warning).toHaveCount(0);
  await expect(clean).toBeVisible();
  expect(errors).toEqual([]);
});
