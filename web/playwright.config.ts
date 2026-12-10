import { defineConfig } from "@playwright/test";

const PY = process.platform === "win32" ? String.raw`.venv\Scripts\python.exe` : ".venv/bin/python";

// E2E chạy trên máy chủ Python thật (cổng 8766, thư mục dự án riêng out/e2e/du-an) bằng trình duyệt Edge có sẵn
// trên Windows: không tải trình duyệt về. Agent dùng model giả theo kịch bản (BIM_AI), không tốn lượt Gemini.
export default defineConfig({
  testDir: "e2e",
  outputDir: "test-results",
  timeout: 60_000,
  workers: 1,
  reporter: [["list"]],
  globalSetup: "./e2e/chuan-bi.ts",
  use: {
    baseURL: "http://127.0.0.1:8766",
    channel: "msedge",
    viewport: { width: 1440, height: 900 },
    locale: "vi-VN",
  },
  webServer: {
    command: `${PY} -m bim_agent web --khong-mo --cong 8766 --du-an out/e2e/du-an`,
    cwd: "..",
    url: "http://127.0.0.1:8766/api/suc-khoe",
    reuseExistingServer: false,
    timeout: 60_000,
    // Model giả theo kịch bản và render giả (chép một ảnh có sẵn): không tốn lượt Gemini, không chạy Blender.
    env: {
      BIM_AI: "gia:web/e2e/kich-ban.json",
      BIM_RENDER: "gia:web/e2e/phoi-canh-mau.png",
      BIM_TU_XUAT: "1",
    },
  },
});
