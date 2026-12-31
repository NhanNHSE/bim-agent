import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";

// Đường đi không cần agent: mở căn mẫu → kết quả → chuyên sâu (chia phòng, nhân bản, xoá) → dựng lại → tải file bản
// thiết kế → mở lại file đó thành dự án mới. Máy chủ thật, không gọi model (kể cả model giả).
test("căn mẫu → chia phòng, thêm bớt cửa → dựng lại → lưu file → mở lại file", async ({ page }) => {
  test.setTimeout(240_000);
  const loi: string[] = [];
  page.on("console", (m) => m.type() === "error" && loi.push(m.text()));
  page.on("pageerror", (e) => loi.push(e.message));

  await page.goto("/");
  const coSan = page.getByRole("region", { name: "Bắt đầu từ bản có sẵn" });
  await expect(coSan.getByRole("button")).toHaveCount(7); // 6 căn mẫu và nút mở file
  await coSan.getByRole("button", { name: /Nhà xưởng/ }).scrollIntoViewIfNeeded();
  await page.waitForFunction(() => [...document.querySelectorAll<HTMLImageElement>(".the-mau img")].every((i) => i.naturalWidth > 0));
  await page.screenshot({ path: "e2e/anh/man-1-can-mau.png", fullPage: true });
  await coSan.getByRole("button", { name: /Biệt thự tân cổ điển/ }).click();

  await expect(page).toHaveURL(/\/du-an\/biet-thu-3-tang/);
  await expect(page.getByRole("heading", { name: "Dựng bản có sẵn" })).toBeVisible();
  await page.screenshot({ path: "e2e/anh/man-2-dung-can-mau.png", fullPage: true });
  await expect(page.getByRole("heading", { name: "Đã dựng xong" })).toBeVisible({ timeout: 60_000 });
  await expect(page.getByText("0 lỗi")).toBeVisible();

  // ── chuyên sâu: nút thêm, chia, nhân bản, xoá ──
  await page.getByRole("link", { name: /Chế độ chuyên sâu đang tắt/ }).click();
  const cay = page.getByRole("navigation", { name: "Cấu trúc bản thiết kế" });
  const nut = page.getByRole("group", { name: "Thêm, nhân bản, xoá" });
  const nhap = page.getByRole("region", { name: /^Thay đổi chưa dựng/ });
  await cay.getByRole("button", { name: /^Phòng bếp|^Bếp/ }).first().click();
  await nut.getByRole("button", { name: "Chia đôi phòng" }).click();
  await expect(page.locator("#ten-muc")).toHaveText(/ 2$/); // chọn luôn nửa mới
  await expect(nhap.getByRole("listitem").filter({ hasText: "Thêm" }).first()).toBeVisible();
  await page.screenshot({ path: "e2e/anh/man-5-chia-phong.png", fullPage: true });

  // gộp lại thì hết bản nháp: gộp là phép ngược của chia. Xoá, gộp phải bấm hai lần
  await nut.getByRole("button", { name: /^Gộp vào (Phòng bếp|Bếp)/ }).click();
  await expect(nhap).toBeVisible();
  await nut.getByRole("button", { name: /^Bấm lần nữa: gộp vào/ }).click();
  await expect(page.locator("#ten-muc")).toHaveText(/^(Phòng bếp|Bếp)$/);
  await expect(nhap).toHaveCount(0);

  // lưu chậm mà người dùng đã sang mục khác: lưu xong không kéo người dùng về mục cũ
  await page.route("**/nhap", async (r) => {
    await new Promise((x) => setTimeout(x, 1500));
    await r.continue();
  });
  await nut.getByRole("button", { name: "Chia đôi phòng" }).click();
  await cay.getByRole("button", { name: /^Tầng 3/ }).click();
  await expect(nhap).toBeVisible(); // đã lưu xong
  await expect(page.locator("#ten-muc")).toHaveText("Tầng 3");
  await page.unroute("**/nhap");
  await nhap.getByRole("button", { name: "Huỷ thay đổi" }).click();
  await nhap.getByRole("button", { name: /^Bấm lần nữa để bỏ/ }).click();
  await expect(nhap).toHaveCount(0);

  await cay.getByRole("button", { name: /^Tầng 2/ }).click();
  await nut.getByRole("button", { name: "Thêm ban công" }).click();
  await expect(nhap.getByRole("listitem").filter({ hasText: /^Thêm ban công/ })).toBeVisible();
  await nut.getByRole("button", { name: "Xoá", exact: true }).click();
  await nut.getByRole("button", { name: "Bấm lần nữa: xoá" }).click();
  await expect(page.locator("#ten-muc")).toHaveText("Tầng 2");
  await expect(page.getByText(/Không tìm thấy/)).toHaveCount(0);
  await expect(nhap.getByRole("listitem").filter({ hasText: /^Thêm ban công/ })).toHaveCount(0);

  await cay.getByRole("button", { name: /^Phòng ngủ 1/ }).first().click();
  await nut.getByRole("button", { name: "Thêm cửa sổ" }).click();
  const coCua = nhap.getByRole("listitem").filter({ hasText: /^Thêm cửa sổ/ });
  await expect(coCua.or(page.locator(".hanh-dong-muc .luu-y")).first()).toBeVisible();
  await page.screenshot({ path: "e2e/anh/man-5-them-cua.png", fullPage: true });
  await cay.getByRole("button", { name: /^Bậc tam cấp BAC-sau/ }).click();
  await nut.getByRole("button", { name: "Xoá", exact: true }).click();
  await nut.getByRole("button", { name: "Bấm lần nữa: xoá" }).click();
  await expect(nhap.getByRole("listitem").filter({ hasText: "Bỏ bậc tam cấp BAC-sau" })).toBeVisible();
  await page.getByRole("button", { name: "Kiểm tra đầy đủ và dựng lại" }).click();
  await expect(cay.getByText("Bản thiết kế · phiên bản 2")).toBeVisible({ timeout: 120_000 });

  // ── lưu file rồi mở lại ──
  await page.getByRole("link", { name: /Chế độ chuyên sâu đang bật/ }).click();
  await page.getByRole("link", { name: "Báo cáo" }).click().catch(() => undefined);
  const cho = page.waitForEvent("download");
  await page.getByRole("link", { name: /^Bản thiết kế/ }).click();
  const tai = await cho;
  expect(tai.suggestedFilename()).toMatch(/^biet-thu.*-ban-v002\.json$/);
  const file = await tai.path();
  expect(JSON.parse(readFileSync(file, "utf8")).bac).toHaveLength(1);

  await page.goto("/");
  await page.getByLabel("Chọn file bản thiết kế").setInputFiles({ name: "x.json", mimeType: "application/json", buffer: Buffer.from('{"a":1}') });
  await expect(coSan.getByRole("alert")).toContainText("Đây không phải file bản thiết kế của BIM Agent");
  loi.length = 0; // trình duyệt tự ghi "400" của lần từ chối vừa rồi vào console
  await page.getByLabel("Chọn file bản thiết kế").setInputFiles(file);
  await expect(page).toHaveURL(/\/du-an\/biet-thu/);
  await expect(page.getByText(/^Mở từ file bản thiết kế, đã dựng xong/)).toBeVisible({ timeout: 150_000 });
  await page.screenshot({ path: "e2e/anh/man-3-mo-file.png", fullPage: true });
  expect(loi).toEqual([]);
});
