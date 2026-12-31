import { defineConfig } from "@playwright/test";
import chuanBi from "./e2e/chuan-bi";

const PY = process.platform === "win32" ? String.raw`.venv\Scripts\python.exe` : ".venv/bin/python";

// Mỗi file test chạy song song với một máy chủ riêng (cổng và thư mục dự án riêng), vì máy chủ chỉ làm một việc nặng
// mỗi lúc: dùng chung thì luồng này phải đợi luồng kia xuất hồ sơ.
const LUONG = [
  { name: "khung", cong: 8766 },
  { name: "luong-agent", cong: 8767 },
  { name: "mo-co-san", cong: 8768 },
  { name: "keo-tha", cong: 8769 },
];

// Dọn trước khi máy chủ khởi động (globalSetup chạy sau webServer: máy chủ đã kịp chạy tiếp việc của lần trước và giữ
// file). Tiến trình test con cũng nạp file này, chúng không được dọn.
if (process.env.TEST_WORKER_INDEX === undefined) chuanBi();

// E2E chạy trên máy chủ Python thật (dự án thử ở out/e2e/du-an/<luồng>) bằng trình duyệt Edge có sẵn trên Windows:
// không tải trình duyệt về. Agent dùng model giả theo kịch bản (BIM_AI), không tốn lượt Gemini.
export default defineConfig({
  testDir: "e2e",
  outputDir: "test-results",
  timeout: 60_000,
  expect: { timeout: 20_000 }, // máy đang bận việc khác thì lưu bản nháp có thể mất hơn 5 giây mặc định
  workers: LUONG.length,
  reporter: [["list"]],
  use: { channel: "msedge", viewport: { width: 1440, height: 900 }, locale: "vi-VN", actionTimeout: 20_000 },
  projects: LUONG.map(({ name, cong }) => ({
    name,
    testMatch: `${name}.spec.ts`,
    use: { baseURL: `http://127.0.0.1:${cong}` },
  })),
  webServer: LUONG.map(({ name, cong }) => ({
    command: `${PY} -m bim_agent web --khong-mo --cong ${cong} --du-an out/e2e/du-an/${name}`,
    cwd: "..",
    url: `http://127.0.0.1:${cong}/api/suc-khoe`,
    reuseExistingServer: false,
    timeout: 60_000,
    // Model giả theo kịch bản và render giả (chép một ảnh có sẵn): không tốn lượt Gemini, không chạy Blender.
    env: {
      BIM_AI: "gia:web/e2e/kich-ban.json",
      BIM_RENDER: "gia:web/e2e/phoi-canh-mau.png",
      BIM_TU_XUAT: "1",
    },
  })),
});
