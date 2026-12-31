import { mkdirSync, rmSync } from "node:fs";
import { resolve } from "node:path";

// Mỗi lần chạy e2e bắt đầu với thư mục dự án trống và thư mục ảnh chụp mới.
export default function chuanBi() {
  rmSync(resolve(import.meta.dirname, "../../out/e2e/du-an"), { recursive: true, force: true, maxRetries: 10, retryDelay: 300 });
  rmSync(resolve(import.meta.dirname, "anh"), { recursive: true, force: true }); // không sót ảnh của màn đã đổi
  mkdirSync(resolve(import.meta.dirname, "anh"), { recursive: true });
}
