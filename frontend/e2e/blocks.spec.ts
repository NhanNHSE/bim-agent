import { expect, test } from "@playwright/test";
import { collectConsoleErrors } from "./helpers";

// Thêm, nhân bản khối nhà, thêm hầm và dốc xe ở chế độ chuyên sâu: máy chủ thật, không gọi AI.
test("nhân bản khối thành nhà chữ U, thêm khối bên cạnh, thêm hầm và dốc xe; hoàn tác", async ({ page }) => {
  test.setTimeout(150_000);
  const errors = collectConsoleErrors(page);
  await page.goto("/");
  const readyMade = page.getByRole("region", { name: "Bắt đầu từ bản có sẵn" });
  await readyMade.getByRole("button", { name: /Trường/ }).click();
  await expect(page.getByRole("heading", { name: "Đã dựng xong" })).toBeVisible({ timeout: 90_000 });
  await page.getByRole("link", { name: /Chế độ chuyên sâu đang tắt/ }).click();
  await expect(page.getByRole("region", { name: /^Mặt bằng tầng 1/ })).toBeVisible();
  const editor = page.url().split("?")[0];
  const open = (id: string) => page.goto(`${editor}?chon=${id}`);

  const title = page.locator("#ten-muc");
  const actions = page.getByRole("group", { name: "Thêm, nhân bản, xoá" });
  const draft = page.getByRole("region", { name: /^Thay đổi chưa dựng/ });
  const undo = async () => {
    await page.locator("h1, h2").first().click(); // ra khỏi ô nhập để Ctrl+Z là của bản nháp
    await page.keyboard.press("Control+z");
    await expect(draft).toHaveCount(0);
  };

  // dãy phòng nhô ra ở một đầu: bản sao sang đầu kia, hỏi quay mặt thế nào; đối xứng thì hai hành lang cùng nhìn vào
  // sân
  await open("K-B");
  await actions.getByRole("button", { name: "Nhân bản khối" }).click();
  await page.getByRole("group", { name: "Bản sao quay mặt thế nào?" })
    .getByRole("button", { name: "Đối xứng với khối gốc" }).click();
  await expect(title).toHaveText("Khối K-B-2");
  await expect(draft.getByText(/^Xem thêm \d+ thay đổi$/)).toBeVisible(); // vài chục dòng thì gập bớt
  await expect(draft.getByText("Thêm WC nam 2 (WCB1-3)")).toBeVisible();
  await page.screenshot({ path: "e2e/screenshots/man-5-nhan-ban-khoi.png", fullPage: true });
  // thêm dãy thứ hai thì mỗi tầng quá 200 học sinh, hai thang cũ hẹp hơn mức đòi: đúng hai cảnh báo đó, không gì khác
  const problems = page.getByRole("region", { name: "Khối K-B-2" }).getByRole("article");
  await expect(problems).toHaveText([
    /CT-TA-1 là cầu thang chính.*210 học sinh/,
    /CT-TA-2 là cầu thang chính.*210 học sinh/,
  ]);
  await undo();

  // thêm khối: hỏi phía và số tầng; "Thôi" thì không làm gì; làm xong báo cửa sổ nào đã bỏ
  await open("K-A");
  const ask = page.getByRole("group", { name: "Đặt khối mới ở đâu?" });
  const addBlock = actions.getByRole("button", { name: "Thêm khối bên cạnh" });
  await addBlock.click();
  await expect(ask.getByRole("button").first()).toBeFocused();
  await page.screenshot({ path: "e2e/screenshots/man-5-hoi-cach.png", fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({ path: "e2e/screenshots/man-5-hoi-cach-dien-thoai.png" });
  await page.setViewportSize({ width: 1440, height: 900 });
  await ask.getByRole("button", { name: "Thôi" }).click();
  await expect(ask).toHaveCount(0);
  await expect(draft).toHaveCount(0);
  await addBlock.click();
  await ask.getByRole("button", { name: /^Bên phải, 3 tầng/ }).click();
  await expect(title).toHaveText("Phòng mới");
  await expect(page.getByRole("status").filter({ hasText: "vì khối mới che mất" })).toContainText("Đã bỏ cửa sổ WP-C-1, WP-C-2");
  await expect(page.getByText("không phát sinh vấn đề mới")).toBeVisible();
  await page.screenshot({ path: "e2e/screenshots/man-5-them-khoi.png", fullPage: true });
  await undo();

  // tầng hầm rồi dốc xe xuống hầm
  await open("T1");
  await actions.getByRole("button", { name: "Thêm tầng hầm" }).click();
  await expect(title).toHaveText("Tầng hầm");
  await actions.getByRole("button", { name: "Thêm dốc xe" }).click();
  await page.getByRole("group", { name: "Đặt dốc xe ở phía nào?" }).getByRole("button", { name: /^Phía trước/ }).click();
  await expect(title).toHaveText("Dốc xe DX1");
  await expect(page.getByRole("img", { name: /^Mặt bằng tầng 1, mục đang chọn/ })).toBeVisible();
  await expect(page.getByText("không phát sinh vấn đề mới")).toBeVisible();
  await page.screenshot({ path: "e2e/screenshots/man-5-doc-xe.png", fullPage: true });
  expect(errors).toEqual([]);
});
