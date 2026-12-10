import { expect, test, type Page } from "@playwright/test";

// Màn 1 → 2 → 3 (kết quả: 3D, ảnh, báo cáo, tải về, sửa bằng lời, hoàn tác), và màn 1 → 6 (hỏi lại) → trả lời → 2,
// trên máy chủ thật với model giả (e2e/kich-ban.json). Chụp màn hình để so bằng mắt với bản phác.

function batLoiConsole(page: Page): string[] {
  const loi: string[] = [];
  page.on("console", (m) => m.type() === "error" && loi.push(m.text()));
  page.on("pageerror", (e) => loi.push(e.message));
  return loi;
}

test("mô tả → agent làm từng bước, tự sửa lỗi → kết quả: 3D, báo cáo, tải về, sửa bằng lời, hoàn tác", async ({
  page,
}) => {
  test.setTimeout(240_000);
  const loi = batLoiConsole(page);
  await page.goto("/");
  await page.getByRole("button", { name: /Biệt thự/ }).click();
  await page.getByRole("button", { name: "Bắt đầu thiết kế" }).click();

  await expect(page).toHaveURL(/\/du-an\/biet-thu-/);
  await expect(page.getByRole("heading", { name: "Agent đang làm" })).toBeVisible();
  await expect(page.getByText(/Đang thiết kế · vòng/)).toBeVisible();
  await expect(page.getByText("Hiểu mô tả", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Dừng agent" })).toBeVisible();

  // vòng 1 tìm thấy lỗi, vòng 2 đã sửa; có ảnh xem trước
  await expect(page.getByText("Đã sửa ở vòng 2 (bản v002)")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText(/LỖI · CÔNG NĂNG/)).toBeVisible();
  await expect(page.getByText(/Ảnh xem trước nhẹ · bản v002 · tự chấm 7,6\/10/)).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText("Chiều cao tầng")).toBeVisible();
  await page.screenshot({ path: "e2e/anh/man-2-dang-lam.png", fullPage: true });

  // ── Màn 3: agent xong thì sang màn kết quả ──
  await expect(page.getByRole("heading", { name: /Đã xong sau \d+ vòng/ })).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText(/· phiên bản 2$/)).toBeVisible();
  await expect(page.getByText("0 lỗi")).toBeVisible();
  await expect(page.getByRole("link", { name: "Dự án mới" })).toBeVisible();
  await expect(page.getByRole("tab", { name: "3D" })).toHaveAttribute("aria-selected", "true");

  // 3D: tải xong glb thì hiện nút góc nhìn; bấm vào giữa hình chọn được một cấu kiện
  await expect(page.getByRole("group", { name: "Góc nhìn" })).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText("Phiên bản 2", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Mặt trước" }).click();
  await expect(page.getByRole("button", { name: "Mặt trước" })).toHaveAttribute("aria-pressed", "true");
  await page.getByRole("button", { name: "Phối cảnh" }).click();
  await page.waitForTimeout(800); // camera dừng trôi (damping)
  await page.locator(".khung-ve canvas").click();
  const nho = page.getByRole("button", { name: /^Nhờ agent sửa/ });
  await expect(nho).toBeVisible();
  await page.screenshot({ path: "e2e/anh/man-3-ket-qua.png", fullPage: true });
  await nho.click();
  const o = page.getByLabel("Sửa bằng lời");
  await expect(o).toHaveValue(/\(.+\): $/);
  await expect(o).toBeFocused();

  // Báo cáo kiểm tra: các nhóm và bảng các vòng
  await page.getByRole("button", { name: "Xem agent đã làm gì qua từng vòng" }).click();
  await expect(page.getByRole("tab", { name: "Báo cáo kiểm tra" })).toHaveAttribute("aria-selected", "true");
  await expect(page.getByRole("heading", { name: "Kết quả kiểm tra phiên bản 2" })).toBeVisible();
  for (const ten of ["Yêu cầu trong mô tả", "Công năng", "Quy chuẩn", "Kết cấu sơ bộ", "Hình ảnh tự chấm"])
    await expect(page.locator(".ten-kiem", { hasText: ten })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Agent đã sửa gì qua từng vòng" })).toBeVisible();
  await expect(page.locator(".dong-vong").first()).toContainText("Vòng 1");

  // Tải về: xuất xong thì có bản vẽ, bảng khối lượng; mọi đường dẫn tải đều trả file
  await expect(page.getByRole("link", { name: /Bản vẽ\s*\.pdf/ })).toBeVisible({ timeout: 90_000 });
  await expect(page.getByRole("link", { name: /Khối lượng, chi phí/ })).toBeVisible();
  const links = await page.locator(".o-tai").evaluateAll((as) => as.map((a) => (a as HTMLAnchorElement).href));
  expect(links.length).toBeGreaterThanOrEqual(5);
  for (const href of links) expect((await page.request.get(href)).status(), href).toBe(200);
  await page.screenshot({ path: "e2e/anh/man-3-bao-cao.png", fullPage: true });

  await page.getByRole("tab", { name: "Ảnh render" }).click();
  await expect(page.locator(".anh-lon img")).toBeVisible();
  await page.screenshot({ path: "e2e/anh/man-3-anh.png", fullPage: true });

  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole("tab", { name: "3D" }).click();
  await page.screenshot({ path: "e2e/anh/man-3-dien-thoai.png", fullPage: true });
  await page.setViewportSize({ width: 1440, height: 900 });

  // Sửa bằng lời → agent làm (màn 2) → quay lại màn kết quả với câu trả lời mới, hoàn tác được
  await o.fill("Đổi phòng ngủ thành phòng làm việc");
  await page.getByRole("button", { name: "Gửi", exact: true }).click();
  await expect(page.getByText("Bạn nhắn")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText("Đã đổi phòng ngủ thành phòng làm việc.")).toBeVisible({ timeout: 60_000 });
  await expect(page.getByText(/· phiên bản 3$/)).toBeVisible();
  await expect(page.locator(".bong-nguoi", { hasText: "Đổi phòng ngủ thành phòng làm việc" })).toBeVisible();
  await page.screenshot({ path: "e2e/anh/man-3-sau-sua.png", fullPage: true });
  await page.getByRole("button", { name: "Hoàn tác" }).click();
  await expect(page.getByRole("heading", { name: "Đã quay lại bản trước" })).toBeVisible({ timeout: 60_000 });
  await expect(page.getByText(/· phiên bản 4$/)).toBeVisible();
  await expect(page.getByText(/Đã quay lại bản v002, lưu thành bản mới v004/)).toBeVisible();
  expect(loi).toEqual([]);
});

const MO_TA_PHO =
  "Nhà phố 4 tầng trên lô 4 × 16 m. Tầng 1 để 2 ô tô đỗ song song và phòng khách. Mỗi tầng trên có 3 phòng ngủ, " +
  "phòng nào cũng có WC riêng và cửa sổ nhìn ra mặt tiền. Sân thượng có hồ bơi.";

test("mô tả mâu thuẫn → agent hỏi lại → chọn cách xử lý → agent làm tiếp", async ({ page }) => {
  test.setTimeout(120_000);
  const loi = batLoiConsole(page);
  await page.goto("/");
  await page.getByLabel("Mô tả công trình").fill(MO_TA_PHO);
  await page.getByRole("button", { name: "Bắt đầu thiết kế" }).click();

  await expect(page.getByText("Cần bạn trả lời · 2 câu")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText("CHỖ 1 / 2 · KHÔNG ĐỦ CHỖ")).toBeVisible();
  await expect(page.getByText("CHỖ 2 / 2 · HAI YÊU CẦU NGƯỢC NHAU")).toBeVisible();
  await expect(page.getByText("Khuyên dùng")).toHaveCount(2);
  await expect(page.getByText("Hồ bơi trên sân thượng")).toBeVisible();

  const tiep = page.getByRole("button", { name: "Tiếp tục thiết kế" });
  await expect(tiep).toBeDisabled();
  await page.getByRole("radio", { name: /Chỉ đỗ 1 ô tô/ }).check();
  await expect(page.getByText("Đã chọn 1 / 2 chỗ")).toBeVisible();
  await page.screenshot({ path: "e2e/anh/man-6-hoi-lai.png", fullPage: true });
  await page.getByRole("radio", { name: /1 phòng ra mặt tiền/ }).check();
  await expect(page.getByText("Đã chọn đủ. Agent sẽ bắt đầu thiết kế.")).toBeVisible();

  await tiep.click();
  await expect(page.getByText("Bạn trả lời")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText(/tôi chọn "Chỉ đỗ 1 ô tô"/)).toBeVisible();
  await expect(page.getByRole("heading", { name: /Đã xong/ })).toBeVisible({ timeout: 30_000 });

  await page.setViewportSize({ width: 390, height: 844 });
  await page.goBack();
  await page.goForward();
  expect(loi).toEqual([]);
});

test("dự án không có thì báo rõ", async ({ page }) => {
  await page.goto("/du-an/khong-co-du-an-nay");
  await expect(page.getByRole("heading", { name: "Không mở được dự án" })).toBeVisible();
  await expect(page.getByText("Không có dự án này.")).toBeVisible();
});
