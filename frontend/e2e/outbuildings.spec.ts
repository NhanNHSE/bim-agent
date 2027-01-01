import { expect, test } from "@playwright/test";
import { collectConsoleErrors } from "./helpers";

// Thêm nhà bảo vệ, nhà xe từ mục Khu đất rồi dời đi: máy chủ thật, không gọi AI.
test("thêm nhà bảo vệ và nhà xe ở góc đất, dời đi, xoá cả nhà phụ", async ({ page }) => {
  test.setTimeout(150_000);
  const errors = collectConsoleErrors(page);
  await page.goto("/");
  await page.getByRole("region", { name: "Bắt đầu từ bản có sẵn" }).getByRole("button", { name: /Biệt thự/ }).click();
  await expect(page.getByRole("heading", { name: "Đã dựng xong" })).toBeVisible({ timeout: 90_000 });
  await page.getByRole("link", { name: /Chế độ chuyên sâu đang tắt/ }).click();
  await expect(page.getByRole("region", { name: /^Mặt bằng tầng 1/ })).toBeVisible();
  const editor = page.url().split("?")[0];
  const draft = page.getByRole("region", { name: /^Thay đổi chưa dựng/ });
  const clean = page.getByText("không phát sinh vấn đề mới");

  await page.goto(`${editor}?chon=_khu_dat`);
  const lot = page.getByRole("region", { name: "Khu đất" });
  await lot.getByRole("button", { name: "Thêm nhà bảo vệ" }).click();
  await expect(lot.getByText("Đặt nhà bảo vệ ở đâu?")).toBeVisible();
  await page.screenshot({ path: "e2e/screenshots/man-5-hoi-nha-bao-ve.png", fullPage: true });
  await lot.getByRole("button", { name: /^Phía trước, bên phải/ }).click();
  const guard = page.getByRole("region", { name: "Khối NBV1" });
  await expect(guard).toBeVisible();
  await expect(clean).toBeVisible();

  // đặt xong là dời được ngay
  await guard.getByRole("button", { name: "Dời khối NBV1" }).focus();
  for (let n = 0; n < 6; n++) await page.keyboard.press("ArrowLeft");
  await page.keyboard.press("Enter");
  await expect(draft).toBeVisible();
  await expect(clean).toBeVisible();
  await expect(draft.getByText(/Cột C\d/)).toHaveCount(0); // cột sảnh gần đó ở lại với nhà chính

  await page.goto(`${editor}?chon=_khu_dat`);
  await lot.getByRole("button", { name: "Thêm nhà xe" }).click();
  await lot.getByRole("button", { name: /1 ô tô/ }).click();
  const shed = page.getByRole("region", { name: "Khối NXE1" });
  await expect(shed).toBeVisible();
  await expect(clean).toBeVisible();
  await expect(shed.getByRole("button", { name: "Thêm khối bên cạnh" })).toHaveCount(0);
  await page.screenshot({ path: "e2e/screenshots/man-5-nha-xe.png", fullPage: true });

  await page.goto(`${editor}?chon=XE1`);
  const room = page.getByRole("region", { name: "Nhà để xe" });
  await room.getByRole("button", { name: "Xoá nhà phụ này" }).click();
  await room.getByRole("button", { name: "Bấm lần nữa: xoá nhà phụ này" }).click();
  await expect(draft.getByText(/NXE1/)).toHaveCount(0);
  await expect(clean).toBeVisible();
  expect(errors).toEqual([]);
});
