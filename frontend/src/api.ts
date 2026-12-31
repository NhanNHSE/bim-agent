// Gọi API của máy chủ Python. Lỗi trả về là câu tiếng Việt đọc được (trường "loi" phía máy chủ).

export type SampleDescription = { nhan: string; mo_ta: string };
export type SampleHouse = { ma: string; ten: string; ta: string; anh: string };

export class ApiError extends Error {
  /** Thân câu trả lời lỗi của máy chủ (vd loi_truong: lỗi từng ô nhập ở màn chuyên sâu). */
  details: Record<string, unknown> = {};
}

/** Câu báo cho người dùng từ một lỗi bất kỳ bắt được khi gọi máy chủ. */
export const errorText = (e: unknown): string => (e instanceof ApiError ? e.message : String(e));

/** Đường dẫn API của một dự án: projectApi("nha-a", "nhap") → "/api/du-an/nha-a/nhap". */
export const projectApi = (projectId: string, path = ""): string =>
  `/api/du-an/${encodeURIComponent(projectId)}${path && `/${path}`}`;

async function request<T>(url: string, init?: RequestInit, problem = "Không kết nối được máy chủ."): Promise<T> {
  let response: Response;
  try {
    response = await fetch(url, init);
  } catch {
    throw new ApiError(`${problem} Kiểm tra cửa sổ chạy \`python -m backend web\` còn mở không.`);
  }
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    const error = new ApiError(body.loi ?? `Máy chủ trả lỗi ${response.status}`);
    error.details = body;
    throw error;
  }
  return body as T;
}

const jsonBody = (method: string, body: BodyInit): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body,
});

export const getJson = <T>(url: string): Promise<T> => request<T>(url);

export const sendJson = <T>(url: string, data: unknown, method = "POST"): Promise<T> =>
  request<T>(url, jsonBody(method, JSON.stringify(data)));

/** Gửi nguyên nội dung một file (máy chủ tự đọc và kiểm). */
export const postFile = <T>(url: string, file: File): Promise<T> =>
  request<T>(url, jsonBody("POST", file), "Không gửi được file.");
