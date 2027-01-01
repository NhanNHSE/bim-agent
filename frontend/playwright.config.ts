import { defineConfig } from "@playwright/test";
import cleanup from "./e2e/cleanup";

const PYTHON = process.platform === "win32" ? String.raw`.venv\Scripts\python.exe` : ".venv/bin/python";

// Mỗi file test chạy song song với một máy chủ riêng (cổng và thư mục dự án riêng), vì máy chủ chỉ làm một việc nặng
// mỗi lúc: dùng chung thì file này phải đợi file kia xuất hồ sơ.
const SUITES = [
  { name: "shell", port: 8766 },
  { name: "agent-flow", port: 8767 },
  { name: "ready-made", port: 8768 },
  { name: "plan-drag", port: 8769 },
  { name: "blocks", port: 8770 },
  { name: "move-block", port: 8771 },
  { name: "outbuildings", port: 8772 },
  { name: "fire-spacing", port: 8773 },
];

// Dọn trước khi máy chủ khởi động (globalSetup chạy sau webServer: máy chủ đã kịp chạy tiếp việc của lần trước và giữ
// file). Tiến trình test con cũng nạp file này, chúng không được dọn.
if (process.env.TEST_WORKER_INDEX === undefined) cleanup();

// E2E chạy trên máy chủ Python thật (dự án thử ở out/e2e/du-an/<tên file test>) bằng trình duyệt Edge có sẵn trên Windows:
// không tải trình duyệt về. Agent dùng model giả theo kịch bản (BIM_AI), không tốn lượt Gemini.
export default defineConfig({
  testDir: "e2e",
  outputDir: "test-results",
  timeout: 60_000,
  expect: { timeout: 20_000 }, // máy đang bận việc khác thì lưu bản nháp có thể mất hơn 5 giây mặc định
  workers: SUITES.length,
  reporter: [["list"]],
  use: { channel: "msedge", viewport: { width: 1440, height: 900 }, locale: "vi-VN", actionTimeout: 20_000 },
  projects: SUITES.map(({ name, port }) => ({
    name,
    testMatch: `${name}.spec.ts`,
    use: { baseURL: `http://127.0.0.1:${port}` },
  })),
  webServer: SUITES.map(({ name, port }) => ({
    command: `${PYTHON} -m backend web --khong-mo --cong ${port} --du-an out/e2e/du-an/${name}`,
    cwd: "..",
    url: `http://127.0.0.1:${port}/api/suc-khoe`,
    reuseExistingServer: false,
    timeout: 60_000,
    // Model giả theo kịch bản và render giả (chép một ảnh có sẵn): không tốn lượt Gemini, không chạy Blender.
    env: {
      BIM_AI: "gia:frontend/e2e/fake-agent.json",
      BIM_RENDER: "gia:frontend/e2e/fake-render.png",
      BIM_TU_XUAT: "1",
    },
  })),
});
