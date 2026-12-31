import type { Page } from "@playwright/test";

/** Gom mọi lỗi trang ghi ra console; cuối bài kiểm thì danh sách phải trống. */
export function collectConsoleErrors(page: Page): string[] {
  const errors: string[] = [];
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  page.on("pageerror", (e) => errors.push(e.message));
  return errors;
}
