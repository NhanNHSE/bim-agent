import { mkdirSync, rmSync } from "node:fs";
import { resolve } from "node:path";

/** Mỗi lần chạy e2e bắt đầu với thư mục dự án trống và thư mục ảnh chụp mới (không sót ảnh của màn đã đổi). */
export default function cleanup() {
  const projects = resolve(import.meta.dirname, "../../out/e2e/du-an");
  const screenshots = resolve(import.meta.dirname, "screenshots");
  rmSync(projects, { recursive: true, force: true, maxRetries: 10, retryDelay: 300 });
  rmSync(screenshots, { recursive: true, force: true });
  mkdirSync(screenshots, { recursive: true });
}
