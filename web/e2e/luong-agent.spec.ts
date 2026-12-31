import { expect, test, type Page } from "@playwright/test";

// Màn 1 → 2 → 3 (kết quả: 3D, ảnh, báo cáo, tải về) → 4 (bản vẽ, khối lượng, sửa đơn giá) → sửa bằng lời, hoàn tác
// → 5 (chuyên sâu: sửa thông số, kiểm tra nhanh, dựng lại, so sánh, quay lại, cài đặt);
// và màn 1 → 6 (hỏi lại) → trả lời → 2,
// trên máy chủ thật với model giả (e2e/kich-ban.json). Chụp màn hình để so bằng mắt với bản phác.

function batLoiConsole(page: Page): string[] {
  const loi: string[] = [];
  page.on("console", (m) => m.type() === "error" && loi.push(m.text()));
  page.on("pageerror", (e) => loi.push(e.message));
  return loi;
}

test("mô tả → agent làm từng bước, tự sửa lỗi → kết quả: 3D, báo cáo, bản vẽ, chi phí, sửa bằng lời, hoàn tác", async ({
  page,
}) => {
  test.setTimeout(360_000);
  const loi = batLoiConsole(page);
  await page.goto("/");
  await page.getByRole("form", { name: "Nhập mô tả" }).getByRole("button", { name: /Biệt thự/ }).click();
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
  const the3D = page.getByRole("link", { name: "3D", exact: true });
  await expect(the3D).toHaveAttribute("aria-current", "page");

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
  await expect(page.getByRole("link", { name: "Sửa thông số" })).toHaveAttribute("href", /\/chuyen-sau\?chon=/);
  await page.screenshot({ path: "e2e/anh/man-3-ket-qua.png", fullPage: true });
  await nho.click();
  const o = page.getByLabel("Sửa bằng lời");
  await expect(o).toHaveValue(/\(.+\): $/);
  await expect(o).toBeFocused();

  // Báo cáo kiểm tra: các nhóm và bảng các vòng
  await page.getByRole("button", { name: "Xem agent đã làm gì qua từng vòng" }).click();
  await expect(page).toHaveURL(/\/bao-cao#cac-vong$/);
  await expect(page.getByRole("link", { name: "Báo cáo kiểm tra" })).toHaveAttribute("aria-current", "page");
  await expect(page.locator("#cac-vong")).toBeFocused();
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

  await page.getByRole("link", { name: "Ảnh render" }).click();
  await expect(page.locator(".anh-lon img")).toBeVisible();
  await page.screenshot({ path: "e2e/anh/man-3-anh.png", fullPage: true });

  // ── Màn 4: bản vẽ 2D ──
  await page.getByRole("link", { name: "Bản vẽ 2D" }).click();
  await expect(page).toHaveURL(/\/ban-ve$/);
  const dsTo = page.getByRole("navigation", { name: "Danh sách tờ bản vẽ" }).getByRole("button");
  expect(await dsTo.count()).toBeGreaterThanOrEqual(3);
  await expect(dsTo.first()).toHaveAttribute("aria-current", "true");
  const anhTo = page.locator(".giay img");
  await expect.poll(() => anhTo.evaluate((i: HTMLImageElement) => i.naturalWidth)).toBeGreaterThan(1000);
  await page.screenshot({ path: "e2e/anh/man-4-ban-ve.png", fullPage: true });

  const to2 = dsTo.nth(1);
  const tenTo2 = await to2.locator(".ten-to").innerText();
  await to2.click();
  await expect(to2).toHaveAttribute("aria-current", "true");
  await expect(page.getByRole("heading", { name: `KT-02 · ${tenTo2}` })).toBeVisible();
  await page.getByRole("button", { name: "Phóng to" }).click();
  await page.getByRole("button", { name: "Phóng to" }).click();
  await expect(page.getByRole("button", { name: /Đang phóng 200%/ })).toBeVisible();
  expect(await page.locator(".khung-to").evaluate((e) => e.scrollWidth > e.clientWidth * 1.5)).toBe(true);
  await page.screenshot({ path: "e2e/anh/man-4-phong-to.png" });
  await page.getByRole("button", { name: /về vừa khung/ }).click();
  await expect(page.getByRole("button", { name: "Đang vừa khung" })).toBeVisible();

  // tải từng tờ và cả bộ, PDF và DXF
  for (const ten of ["Tải tờ này (PDF)", "Tải tờ này (DXF)", /^Tải cả bộ \d+ tờ \(PDF\)$/, "Tải cả bộ (DXF)"]) {
    const href = await page.getByRole("link", { name: ten }).getAttribute("href");
    const r = await page.request.get(href!);
    expect(r.status(), href!).toBe(200);
    expect((await r.body()).length, href!).toBeGreaterThan(1000);
  }
  expect(await page.getByRole("link", { name: "Tải tờ này (PDF)" }).getAttribute("href")).toMatch(/KT-02\.pdf$/);

  // ── Màn 4: khối lượng và chi phí; sửa đơn giá thì tổng đổi ngay, tải lại trang vẫn giữ ──
  await page.getByRole("link", { name: "Xem bảng khối lượng" }).click();
  await expect(page).toHaveURL(/\/khoi-luong$/);
  await expect(page.getByRole("heading", { name: "Khối lượng và chi phí · phiên bản 2" })).toBeVisible();
  await expect(page.getByRole("rowheader", { name: "Phần thân" })).toBeVisible();
  const tong = page.locator(".dong-tong.cuoi .so");
  const tongDau = await tong.innerText();
  const oGia = page.locator("input.o-gia").first();
  const giaDau = await oGia.inputValue();
  await oGia.fill("9.999.000");
  await oGia.press("Enter");
  await expect(tong).not.toHaveText(tongDau);
  await expect(oGia).toHaveValue("9.999.000");
  await expect(oGia).toHaveClass(/da-sua/);
  await expect(page.getByText("Bạn đã sửa 1 dòng.")).toBeVisible();

  const oSai = page.locator("input.o-gia").nth(1);
  await oSai.fill("rẻ");
  await oSai.press("Enter");
  await expect(page.getByText("Gõ số đồng, ví dụ 1.950.000")).toBeVisible();
  await expect(oSai).toHaveAttribute("aria-invalid", "true");
  await oSai.press("Escape");
  await expect(page.getByText("Gõ số đồng, ví dụ 1.950.000")).toHaveCount(0);
  await page.screenshot({ path: "e2e/anh/man-4-khoi-luong.png", fullPage: true });

  await page.reload();
  await expect(page.locator("input.o-gia").first()).toHaveValue("9.999.000");
  await expect(tong).not.toHaveText(tongDau);
  const xlsx = await page.getByRole("link", { name: "Tải bảng (.xlsx)" }).getAttribute("href");
  expect((await page.request.get(xlsx!)).status()).toBe(200);

  await page.getByRole("button", { name: "Về toàn bộ giá mẫu" }).click();
  await page.getByRole("button", { name: "Bấm lần nữa để xoá giá đã sửa" }).click();
  await expect(page.locator("input.o-gia").first()).toHaveValue(giaDau);
  await expect(tong).toHaveText(tongDau);
  await expect(page.getByText(/Bạn đã sửa/)).toHaveCount(0);

  // nút lùi của trình duyệt đi qua các thẻ
  await page.goBack();
  await expect(page).toHaveURL(/\/ban-ve$/);
  await page.goForward();
  await expect(page).toHaveURL(/\/khoi-luong$/);

  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({ path: "e2e/anh/man-4-dien-thoai-khoi-luong.png", fullPage: true });
  await page.getByRole("link", { name: "Bản vẽ 2D" }).click();
  await expect(anhTo).toBeVisible();
  await page.screenshot({ path: "e2e/anh/man-4-dien-thoai-ban-ve.png", fullPage: true });
  await the3D.click();
  await expect(page.getByRole("group", { name: "Góc nhìn" })).toBeVisible({ timeout: 30_000 });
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

  // ── Màn 5: chế độ chuyên sâu ──
  await page.getByRole("link", { name: /Chế độ chuyên sâu đang tắt/ }).click();
  await expect(page).toHaveURL(/\/chuyen-sau$/);
  const cay = page.getByRole("navigation", { name: "Cấu trúc bản thiết kế" });
  await expect(cay.getByText("Bản thiết kế · phiên bản 4")).toBeVisible();
  await expect(page.getByRole("link", { name: "Dự án mới" })).toHaveCount(0);
  await cay.getByRole("button", { name: "Mở Phòng khách" }).click();
  await cay.getByRole("button", { name: /^Cửa đi D1/ }).click();
  await expect(page).toHaveURL(/chon=D1$/);
  await expect(page.getByRole("heading", { name: "Cửa đi D1" })).toBeVisible();
  const rong = page.getByLabel("Rộng (m)");
  await expect(rong).toHaveValue("1,6");
  // gõ sai thì báo ngay ở ô, không gửi đi
  await rong.fill("abc");
  await rong.press("Enter");
  await expect(page.getByText("Gõ một số, ví dụ 1,6")).toBeVisible();
  await rong.press("Escape");
  await expect(rong).toHaveValue("1,6");
  // sửa một ô → bản nháp + kiểm tra nhanh; đầu trang báo có thay đổi chưa kiểm tra
  await rong.fill("1,2");
  await rong.press("Enter");
  const nhap = page.getByRole("region", { name: "Thay đổi chưa dựng (1)" });
  await expect(nhap.getByRole("listitem")).toHaveText(["Cửa đi D1: rộng 1,6 → 1,2 m"]);
  await expect(page.getByText(/^Kiểm tra nhanh trên bản nháp/)).toBeVisible();
  await expect(page.getByText("Phiên bản 4 · có thay đổi chưa kiểm tra")).toBeVisible();
  await expect(page.getByText("Bản nháp · đang sửa")).toBeVisible();
  await page.screenshot({ path: "e2e/anh/man-5-chuyen-sau.png", fullPage: true });
  await page.getByRole("button", { name: "Xem dạng mã" }).click();
  await expect(page.getByLabel("Dữ liệu của Cửa đi D1")).toContainText('"rong_m": 1.2');
  await page.getByRole("button", { name: "Thông số" }).click();
  await expect(rong).toHaveValue("1,2");

  // kiểm tra đầy đủ và dựng lại → phiên bản mới do bạn sửa tay, bản nháp hết
  await page.getByRole("button", { name: "Kiểm tra đầy đủ và dựng lại" }).click();
  await expect(cay.getByText("Bản thiết kế · phiên bản 5")).toBeVisible({ timeout: 90_000 });
  const lichSu = page.getByRole("region", { name: "Lịch sử phiên bản" });
  const dangDung = lichSu.locator(".ds-phien-ban > li.dang-dung");
  await expect(dangDung).toContainText("Phiên bản 5");
  await expect(dangDung).toContainText("Bạn, sửa tay");
  await expect(page.getByText("Thay đổi chưa dựng")).toHaveCount(0);
  await expect(page.getByRole("banner").getByText(/· phiên bản 5$/)).toBeVisible();

  // so sánh với bản trước rồi quay lại bản đó (lưu thành bản mới)
  const v4 = lichSu.locator(".ds-phien-ban > li").filter({ hasText: "Phiên bản 4" });
  await v4.getByRole("button", { name: "So sánh" }).click();
  await expect(v4.getByText("Cửa đi D1: rộng 1,6 → 1,2 m")).toBeVisible();
  await page.screenshot({ path: "e2e/anh/man-5-lich-su.png", fullPage: true });
  await v4.getByRole("button", { name: "Quay lại bản này" }).click();
  await expect(cay.getByText("Bản thiết kế · phiên bản 6")).toBeVisible({ timeout: 90_000 });
  await expect(dangDung).toContainText("Quay lại bản v004");
  await expect(rong).toHaveValue("1,6");

  // cài đặt agent: kiểm giới hạn, lưu
  const caiDat = page.getByRole("region", { name: "Cài đặt agent" });
  await caiDat.getByRole("button", { name: "Sửa cài đặt" }).click();
  const soVong = caiDat.getByLabel("Số vòng tự sửa tối đa");
  await soVong.fill("40");
  await caiDat.getByRole("button", { name: "Lưu" }).click();
  await expect(caiDat.getByText("Số vòng là số nguyên từ 1 tới 15.")).toBeVisible();
  await soVong.fill("6");
  await caiDat.getByRole("button", { name: "Lưu" }).click();
  await expect(caiDat.locator("dd").first()).toHaveText("6");

  await page.setViewportSize({ width: 390, height: 844 });
  await expect(cay).toBeVisible();
  await page.screenshot({ path: "e2e/anh/man-5-dien-thoai.png", fullPage: true });
  await page.setViewportSize({ width: 1440, height: 900 });
  // tắt công tắc thì về màn kết quả
  await page.getByRole("link", { name: /Chế độ chuyên sâu đang bật/ }).click();
  await expect(page).toHaveURL(/\/du-an\/biet-thu-[^/]+$/);
  await expect(page.getByRole("link", { name: "Dự án mới" })).toBeVisible();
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
  await page.goto("/du-an/khong-co-du-an-nay/linh-tinh");
  await expect(page.getByRole("heading", { name: "Không có trang này" })).toBeVisible();
});
