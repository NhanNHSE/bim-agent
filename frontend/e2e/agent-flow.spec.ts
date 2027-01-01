import { expect, test } from "@playwright/test";
import { collectConsoleErrors } from "./helpers";

// Màn 1 → 2 → 3 (kết quả: 3D, ảnh, báo cáo, tải về) → 4 (bản vẽ, khối lượng, sửa đơn giá) → sửa bằng lời, hoàn tác
// → 5 (chuyên sâu: sửa thông số, kiểm tra nhanh, dựng lại, so sánh, quay lại, cài đặt);
// và màn 1 → 6 (hỏi lại) → trả lời → 2,
// trên máy chủ thật với model giả (e2e/fake-agent.json). Chụp màn hình để so bằng mắt với bản phác.

test("mô tả → agent làm từng bước, tự sửa lỗi → kết quả: 3D, báo cáo, bản vẽ, chi phí, sửa bằng lời, hoàn tác", async ({
  page,
}) => {
  test.setTimeout(360_000);
  const errors = collectConsoleErrors(page);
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
  await page.screenshot({ path: "e2e/screenshots/man-2-dang-lam.png", fullPage: true });

  // ── Màn 3: agent xong thì sang màn kết quả ──
  await expect(page.getByRole("heading", { name: /Đã xong sau \d+ vòng/ })).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText(/· phiên bản 2$/)).toBeVisible();
  await expect(page.getByText("0 lỗi")).toBeVisible();
  await expect(page.getByRole("link", { name: "Dự án mới" })).toBeVisible();
  const tab3d = page.getByRole("link", { name: "3D", exact: true });
  await expect(tab3d).toHaveAttribute("aria-current", "page");

  // 3D: tải xong glb thì hiện nút góc nhìn; bấm vào giữa hình chọn được một cấu kiện
  await expect(page.getByRole("group", { name: "Góc nhìn" })).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText("Phiên bản 2", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Mặt trước" }).click();
  await expect(page.getByRole("button", { name: "Mặt trước" })).toHaveAttribute("aria-pressed", "true");
  await page.getByRole("button", { name: "Phối cảnh" }).click();
  await page.waitForTimeout(800); // camera dừng trôi (damping)
  await page.locator(".khung-ve canvas").click();
  const askAgent = page.getByRole("button", { name: /^Nhờ agent sửa/ });
  await expect(askAgent).toBeVisible();
  await expect(page.getByRole("link", { name: "Sửa thông số" })).toHaveAttribute("href", /\/chuyen-sau\?chon=/);
  await page.screenshot({ path: "e2e/screenshots/man-3-ket-qua.png", fullPage: true });
  await askAgent.click();
  const messageBox = page.getByLabel("Sửa bằng lời");
  await expect(messageBox).toHaveValue(/\(.+\): $/);
  await expect(messageBox).toBeFocused();

  // Báo cáo kiểm tra: các nhóm và bảng các vòng
  await page.getByRole("button", { name: "Xem agent đã làm gì qua từng vòng" }).click();
  await expect(page).toHaveURL(/\/bao-cao#cac-vong$/);
  await expect(page.getByRole("link", { name: "Báo cáo kiểm tra" })).toHaveAttribute("aria-current", "page");
  await expect(page.locator("#cac-vong")).toBeFocused();
  await expect(page.getByRole("heading", { name: "Kết quả kiểm tra phiên bản 2" })).toBeVisible();
  for (const name of ["Yêu cầu trong mô tả", "Công năng", "Quy chuẩn", "Kết cấu sơ bộ", "Hình ảnh tự chấm"])
    await expect(page.locator(".ten-kiem", { hasText: name })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Agent đã sửa gì qua từng vòng" })).toBeVisible();
  await expect(page.locator(".dong-vong").first()).toContainText("Vòng 1");

  // Tải về: xuất xong thì có bản vẽ, bảng khối lượng; mọi đường dẫn tải đều trả file
  await expect(page.getByRole("link", { name: /Bản vẽ\s*\.pdf/ })).toBeVisible({ timeout: 90_000 });
  await expect(page.getByRole("link", { name: /Khối lượng, chi phí/ })).toBeVisible();
  const links = await page.locator(".o-tai").evaluateAll((as) => as.map((a) => (a as HTMLAnchorElement).href));
  expect(links.length).toBeGreaterThanOrEqual(5);
  for (const href of links) expect((await page.request.get(href)).status(), href).toBe(200);
  await page.screenshot({ path: "e2e/screenshots/man-3-bao-cao.png", fullPage: true });

  await page.getByRole("link", { name: "Ảnh render" }).click();
  await expect(page.locator(".anh-lon img")).toBeVisible();
  await page.screenshot({ path: "e2e/screenshots/man-3-anh.png", fullPage: true });

  // ảnh chưa có thì bấm để render riêng ảnh đó; đang render vẫn ở màn kết quả; nhìn từ phía khác cũng vậy
  const pictures = page.getByRole("group", { name: "Chọn ảnh" });
  const large = page.locator(".anh-lon img");
  await expect(page.getByText(/ảnh xem trước nhẹ$/)).toBeVisible();
  await pictures.getByRole("button", { name: "Cắt ngang tầng 1" }).click();
  await expect(page.getByText("Chưa có ảnh này.")).toBeVisible();
  await page.screenshot({ path: "e2e/screenshots/man-3-anh-chua-co.png", fullPage: true });
  await page.getByRole("button", { name: "Render ảnh này" }).click();
  await expect(page.getByText(/^Đang render ảnh này/)).toBeVisible();
  await expect(large).toHaveAttribute("src", /\/render\/cat_1\.png\?t=/, { timeout: 30_000 });
  await page.getByRole("group", { name: "Nhìn từ" }).getByRole("button", { name: "Sau, bên phải" }).click();
  await expect(page.getByText("Chưa có ảnh nhìn từ phía này.")).toBeVisible();
  await page.getByRole("button", { name: "Render ảnh này" }).click();
  await expect(large).toHaveAttribute("src", /\/render\/cat_1-sau_phai\.png\?t=/, { timeout: 30_000 });
  await expect.poll(() => large.evaluate((i: HTMLImageElement) => i.naturalWidth)).toBeGreaterThan(100);
  await expect(page.getByRole("link", { name: "Tải ảnh này" })).toHaveAttribute("download", /-cat_1-sau_phai\.png$/);
  await expect(page.getByRole("button", { name: "Render lại" })).toBeVisible();

  // ── Màn 4: bản vẽ 2D ──
  await page.getByRole("link", { name: "Bản vẽ 2D" }).click();
  await expect(page).toHaveURL(/\/ban-ve$/);
  const sheets = page.getByRole("navigation", { name: "Danh sách tờ bản vẽ" }).getByRole("button");
  expect(await sheets.count()).toBeGreaterThanOrEqual(3);
  await expect(sheets.first()).toHaveAttribute("aria-current", "true");
  const sheetImage = page.locator(".giay img");
  await expect.poll(() => sheetImage.evaluate((i: HTMLImageElement) => i.naturalWidth)).toBeGreaterThan(1000);
  await page.screenshot({ path: "e2e/screenshots/man-4-ban-ve.png", fullPage: true });

  const sheet2 = sheets.nth(1);
  const sheet2Name = await sheet2.locator(".ten-to").innerText();
  await sheet2.click();
  await expect(sheet2).toHaveAttribute("aria-current", "true");
  await expect(page.getByRole("heading", { name: `KT-02 · ${sheet2Name}` })).toBeVisible();
  await page.getByRole("button", { name: "Phóng to" }).click();
  await page.getByRole("button", { name: "Phóng to" }).click();
  await expect(page.getByRole("button", { name: /Đang phóng 200%/ })).toBeVisible();
  expect(await page.locator(".khung-to").evaluate((e) => e.scrollWidth > e.clientWidth * 1.5)).toBe(true);
  await page.screenshot({ path: "e2e/screenshots/man-4-phong-to.png" });
  await page.getByRole("button", { name: /về vừa khung/ }).click();
  await expect(page.getByRole("button", { name: "Đang vừa khung" })).toBeVisible();

  // tải từng tờ và cả bộ, PDF và DXF
  for (const name of ["Tải tờ này (PDF)", "Tải tờ này (DXF)", /^Tải cả bộ \d+ tờ \(PDF\)$/, "Tải cả bộ (DXF)"]) {
    const href = await page.getByRole("link", { name }).getAttribute("href");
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
  const total = page.locator(".dong-tong.cuoi .so");
  const initialTotal = await total.innerText();
  const priceInput = page.locator("input.o-gia").first();
  const initialPrice = await priceInput.inputValue();
  await priceInput.fill("9.999.000");
  await priceInput.press("Enter");
  await expect(total).not.toHaveText(initialTotal);
  await expect(priceInput).toHaveValue("9.999.000");
  await expect(priceInput).toHaveClass(/da-sua/);
  await expect(page.getByText("Bạn đã sửa 1 dòng.")).toBeVisible();

  const badInput = page.locator("input.o-gia").nth(1);
  await badInput.fill("rẻ");
  await badInput.press("Enter");
  await expect(page.getByText("Gõ số đồng, ví dụ 1.950.000")).toBeVisible();
  await expect(badInput).toHaveAttribute("aria-invalid", "true");
  await badInput.press("Escape");
  await expect(page.getByText("Gõ số đồng, ví dụ 1.950.000")).toHaveCount(0);
  await page.screenshot({ path: "e2e/screenshots/man-4-khoi-luong.png", fullPage: true });

  await page.reload();
  await expect(page.locator("input.o-gia").first()).toHaveValue("9.999.000");
  await expect(total).not.toHaveText(initialTotal);
  const xlsx = await page.getByRole("link", { name: "Tải bảng (.xlsx)" }).getAttribute("href");
  expect((await page.request.get(xlsx!)).status()).toBe(200);

  await page.getByRole("button", { name: "Về toàn bộ giá mẫu" }).click();
  await page.getByRole("button", { name: "Bấm lần nữa để xoá giá đã sửa" }).click();
  await expect(page.locator("input.o-gia").first()).toHaveValue(initialPrice);
  await expect(total).toHaveText(initialTotal);
  await expect(page.getByText(/Bạn đã sửa/)).toHaveCount(0);

  // ── hạng mục ngoài mô hình: gợi ý điền sẵn số lượng, gõ giá; sửa, xoá; tải lại trang vẫn còn ──
  const ownItem = (name: string) => page.getByRole("row").filter({ hasText: name });
  await page.getByRole("complementary", { name: "Tóm tắt chi phí" }).getByRole("button", { name: "Thêm hạng mục" }).click();
  const form = page.getByRole("form", { name: "Thêm hạng mục" });
  await expect(form.getByLabel("Tên hạng mục")).toBeFocused();
  await form.getByRole("button", { name: "Thêm", exact: true }).click();
  await expect(form.getByText("Gõ tên hạng mục")).toBeVisible();
  await form.getByRole("button", { name: "Tường rào" }).click();
  await expect(form.getByLabel("Số lượng")).not.toHaveValue("");
  await expect(form.getByText(/^Chu vi khu đất/)).toBeVisible();
  await form.getByLabel("Số lượng").fill("62,5");
  await form.getByLabel(/^Đơn giá/).fill("1.200.000");
  await page.screenshot({ path: "e2e/screenshots/man-4-them-hang-muc.png", fullPage: true });
  await form.getByLabel(/^Đơn giá/).press("Enter");
  await expect(ownItem("Tường rào").getByText("75,0")).toBeVisible();
  await expect(total).not.toHaveText(initialTotal);
  await expect(form.getByLabel("Tên hạng mục")).toBeFocused(); // form trống lại để gõ tiếp
  await expect(form.getByRole("button", { name: "Tường rào" })).toHaveCount(0);
  await form.getByRole("button", { name: "Cổng" }).click();
  await form.getByLabel(/^Đơn giá/).fill("20000000");
  await form.getByRole("button", { name: "Thêm", exact: true }).click();
  await expect(ownItem("Cổng").getByText("20,0")).toBeVisible();
  await form.getByRole("button", { name: "Đóng" }).click();
  await expect(page.getByText(/^Trong đó hạng mục tự thêm: 104,5 triệu đồng/)).toBeVisible();

  await page.getByRole("button", { name: "Sửa Cổng" }).click();
  const editForm = page.getByRole("form", { name: "Sửa Cổng" });
  await editForm.getByLabel("Tên hạng mục").fill("Cổng sắt mỹ thuật");
  await editForm.getByRole("button", { name: "Lưu" }).click();
  await expect(editForm).toHaveCount(0);
  await page.getByRole("textbox", { name: /^Đơn giá Cổng sắt/ }).fill("25.000.000");
  await page.getByRole("textbox", { name: /^Đơn giá Cổng sắt/ }).press("Enter");
  await expect(ownItem("Cổng sắt").getByText("25,0")).toBeVisible();
  await page.screenshot({ path: "e2e/screenshots/man-4-hang-muc-tu-them.png", fullPage: true });
  await page.reload();
  await page.getByRole("button", { name: "Xoá Cổng sắt mỹ thuật" }).click();
  await page.getByRole("button", { name: "Bấm lần nữa để xoá Cổng sắt mỹ thuật" }).click();
  await expect(ownItem("Cổng sắt")).toHaveCount(0);
  await expect(ownItem("Tường rào")).toHaveCount(1);

  // nút lùi của trình duyệt đi qua các thẻ
  await page.goBack();
  await expect(page).toHaveURL(/\/ban-ve$/);
  await page.goForward();
  await expect(page).toHaveURL(/\/khoi-luong$/);

  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({ path: "e2e/screenshots/man-4-dien-thoai-khoi-luong.png", fullPage: true });
  await page.getByRole("table").getByRole("button", { name: "Thêm hạng mục" }).click();
  await page.screenshot({ path: "e2e/screenshots/man-4-dien-thoai-them-hang-muc.png", fullPage: true });
  await page.getByRole("link", { name: "Bản vẽ 2D" }).click();
  await expect(sheetImage).toBeVisible();
  await page.screenshot({ path: "e2e/screenshots/man-4-dien-thoai-ban-ve.png", fullPage: true });
  await tab3d.click();
  await expect(page.getByRole("group", { name: "Góc nhìn" })).toBeVisible({ timeout: 30_000 });
  await page.screenshot({ path: "e2e/screenshots/man-3-dien-thoai.png", fullPage: true });
  await page.setViewportSize({ width: 1440, height: 900 });

  // Sửa bằng lời → agent làm (màn 2) → quay lại màn kết quả với câu trả lời mới, hoàn tác được
  await messageBox.fill("Đổi phòng ngủ thành phòng làm việc");
  await page.getByRole("button", { name: "Gửi", exact: true }).click();
  await expect(page.getByText("Bạn nhắn")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText("Đã đổi phòng ngủ thành phòng làm việc.")).toBeVisible({ timeout: 60_000 });
  await expect(page.getByText(/· phiên bản 3$/)).toBeVisible();
  await expect(page.locator(".bong-nguoi", { hasText: "Đổi phòng ngủ thành phòng làm việc" })).toBeVisible();
  await page.screenshot({ path: "e2e/screenshots/man-3-sau-sua.png", fullPage: true });
  await page.getByRole("button", { name: "Hoàn tác" }).click();
  await expect(page.getByRole("heading", { name: "Đã quay lại bản trước" })).toBeVisible({ timeout: 60_000 });
  await expect(page.getByText(/· phiên bản 4$/)).toBeVisible();
  await expect(page.getByText(/Đã quay lại bản v002, lưu thành bản mới v004/)).toBeVisible();

  // ── Màn 5: chế độ chuyên sâu ──
  await page.getByRole("link", { name: /Chế độ chuyên sâu đang tắt/ }).click();
  await expect(page).toHaveURL(/\/chuyen-sau$/);
  const tree = page.getByRole("navigation", { name: "Cấu trúc bản thiết kế" });
  await expect(tree.getByText("Bản thiết kế · phiên bản 4")).toBeVisible();
  await expect(page.getByRole("link", { name: "Dự án mới" })).toHaveCount(0);
  await tree.getByRole("button", { name: "Mở Phòng khách" }).click();
  await tree.getByRole("button", { name: /^Cửa đi D1/ }).click();
  await expect(page).toHaveURL(/chon=D1$/);
  await expect(page.getByRole("heading", { name: "Cửa đi D1" })).toBeVisible();
  const widthInput = page.getByLabel("Rộng (m)");
  await expect(widthInput).toHaveValue("1,6");
  // gõ sai thì báo ngay ở ô, không gửi đi
  await widthInput.fill("abc");
  await widthInput.press("Enter");
  await expect(page.getByText("Gõ một số, ví dụ 1,6")).toBeVisible();
  await widthInput.press("Escape");
  await expect(widthInput).toHaveValue("1,6");
  // sửa một ô → bản nháp + kiểm tra nhanh; đầu trang báo có thay đổi chưa kiểm tra
  await widthInput.fill("1,2");
  await widthInput.press("Enter");
  const draft = page.getByRole("region", { name: "Thay đổi chưa dựng (1)" });
  await expect(draft.getByRole("listitem")).toHaveText(["Cửa đi D1: rộng 1,6 → 1,2 m"]);
  await expect(page.getByText(/^Kiểm tra nhanh trên bản nháp/)).toBeVisible();
  await expect(page.getByText("Phiên bản 4 · có thay đổi chưa kiểm tra")).toBeVisible();
  await expect(page.getByText("Bản nháp · đang sửa")).toBeVisible();
  await page.screenshot({ path: "e2e/screenshots/man-5-chuyen-sau.png", fullPage: true });
  await page.getByRole("button", { name: "Xem dạng mã" }).click();
  await expect(page.getByLabel("Dữ liệu của Cửa đi D1")).toContainText('"rong_m": 1.2');
  await page.getByRole("button", { name: "Thông số" }).click();
  await expect(widthInput).toHaveValue("1,2");

  // kiểm tra đầy đủ và dựng lại → phiên bản mới do bạn sửa tay, bản nháp hết
  await page.getByRole("button", { name: "Kiểm tra đầy đủ và dựng lại" }).click();
  await expect(tree.getByText("Bản thiết kế · phiên bản 5")).toBeVisible({ timeout: 90_000 });
  const history = page.getByRole("region", { name: "Lịch sử phiên bản" });
  const currentVersion = history.locator(".ds-phien-ban > li.dang-dung");
  await expect(currentVersion).toContainText("Phiên bản 5");
  await expect(currentVersion).toContainText("Bạn, sửa tay");
  await expect(page.getByText("Thay đổi chưa dựng")).toHaveCount(0);
  await expect(page.getByRole("banner").getByText(/· phiên bản 5$/)).toBeVisible();

  // so sánh với bản trước rồi quay lại bản đó (lưu thành bản mới)
  const v4 = history.locator(".ds-phien-ban > li").filter({ hasText: "Phiên bản 4" });
  await v4.getByRole("button", { name: "So sánh" }).click();
  await expect(v4.getByText("Cửa đi D1: rộng 1,6 → 1,2 m")).toBeVisible();
  await page.screenshot({ path: "e2e/screenshots/man-5-lich-su.png", fullPage: true });
  await v4.getByRole("button", { name: "Quay lại bản này" }).click();
  await expect(tree.getByText("Bản thiết kế · phiên bản 6")).toBeVisible({ timeout: 90_000 });
  await expect(currentVersion).toContainText("Quay lại bản v004");
  await expect(widthInput).toHaveValue("1,6");

  // cài đặt agent: kiểm giới hạn, lưu
  const settings = page.getByRole("region", { name: "Cài đặt agent" });
  await settings.getByRole("button", { name: "Sửa cài đặt" }).click();
  const rounds = settings.getByLabel("Số vòng tự sửa tối đa");
  await rounds.fill("40");
  await settings.getByRole("button", { name: "Lưu" }).click();
  await expect(settings.getByText("Số vòng là số nguyên từ 1 tới 15.")).toBeVisible();
  await rounds.fill("6");
  await settings.getByRole("button", { name: "Lưu" }).click();
  await expect(settings.locator("dd").first()).toHaveText("6");

  await page.setViewportSize({ width: 390, height: 844 });
  await expect(tree).toBeVisible();
  await page.screenshot({ path: "e2e/screenshots/man-5-dien-thoai.png", fullPage: true });
  await page.setViewportSize({ width: 1440, height: 900 });
  // tắt công tắc thì về màn kết quả
  await page.getByRole("link", { name: /Chế độ chuyên sâu đang bật/ }).click();
  await expect(page).toHaveURL(/\/du-an\/biet-thu-[^/]+$/);
  await expect(page.getByRole("link", { name: "Dự án mới" })).toBeVisible();
  expect(errors).toEqual([]);
});

const TOWNHOUSE_DESCRIPTION =
  "Nhà phố 4 tầng trên lô 4 × 16 m. Tầng 1 để 2 ô tô đỗ song song và phòng khách. Mỗi tầng trên có 3 phòng ngủ, " +
  "phòng nào cũng có WC riêng và cửa sổ nhìn ra mặt tiền. Sân thượng có hồ bơi.";

test("mô tả mâu thuẫn → agent hỏi lại → chọn cách xử lý → agent làm tiếp", async ({ page }) => {
  test.setTimeout(240_000);
  const errors = collectConsoleErrors(page);
  await page.goto("/");
  await page.getByLabel("Mô tả công trình").fill(TOWNHOUSE_DESCRIPTION);
  await page.getByRole("button", { name: "Bắt đầu thiết kế" }).click();

  // mỗi lúc một việc nặng: phải đợi máy xuất xong hồ sơ của dự án ở bài trên (gần một phút khi máy bận)
  await expect(page.getByText("Cần bạn trả lời · 2 câu")).toBeVisible({ timeout: 120_000 });
  await expect(page.getByText("CHỖ 1 / 2 · KHÔNG ĐỦ CHỖ")).toBeVisible();
  await expect(page.getByText("CHỖ 2 / 2 · HAI YÊU CẦU NGƯỢC NHAU")).toBeVisible();
  await expect(page.getByText("Khuyên dùng")).toHaveCount(2);
  await expect(page.getByText("Hồ bơi trên sân thượng")).toBeVisible();

  const continueButton = page.getByRole("button", { name: "Tiếp tục thiết kế" });
  await expect(continueButton).toBeDisabled();
  await page.getByRole("radio", { name: /Chỉ đỗ 1 ô tô/ }).check();
  await expect(page.getByText("Đã chọn 1 / 2 chỗ")).toBeVisible();
  await page.screenshot({ path: "e2e/screenshots/man-6-hoi-lai.png", fullPage: true });
  await page.getByRole("radio", { name: /1 phòng ra mặt tiền/ }).check();
  await expect(page.getByText("Đã chọn đủ. Agent sẽ bắt đầu thiết kế.")).toBeVisible();

  await continueButton.click();
  await expect(page.getByText("Bạn trả lời")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText(/tôi chọn "Chỉ đỗ 1 ô tô"/)).toBeVisible();
  await expect(page.getByRole("heading", { name: /Đã xong/ })).toBeVisible({ timeout: 30_000 });

  await page.setViewportSize({ width: 390, height: 844 });
  await page.goBack();
  await page.goForward();
  expect(errors).toEqual([]);
});

test("dự án không có thì báo rõ", async ({ page }) => {
  await page.goto("/du-an/khong-co-du-an-nay");
  await expect(page.getByRole("heading", { name: "Không mở được dự án" })).toBeVisible();
  await expect(page.getByText("Không có dự án này.")).toBeVisible();
  await page.goto("/du-an/khong-co-du-an-nay/linh-tinh");
  await expect(page.getByRole("heading", { name: "Không có trang này" })).toBeVisible();
});
