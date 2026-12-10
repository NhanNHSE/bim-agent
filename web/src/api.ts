// Gọi API của máy chủ Python. Lỗi trả về câu tiếng Việt đọc được (trường "loi" phía máy chủ).

export class LoiApi extends Error {}

async function doc<T>(r: Response): Promise<T> {
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw new LoiApi(body.loi ?? `Máy chủ trả lỗi ${r.status}`);
  return body as T;
}

export async function layJson<T>(url: string): Promise<T> {
  try {
    return await doc<T>(await fetch(url));
  } catch (e) {
    if (e instanceof LoiApi) throw e;
    throw new LoiApi("Không kết nối được máy chủ. Kiểm tra cửa sổ chạy `python -m bim_agent web` còn mở không.");
  }
}

export async function guiJson<T>(url: string, data: unknown, method = "POST"): Promise<T> {
  try {
    return await doc<T>(
      await fetch(url, { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) }),
    );
  } catch (e) {
    if (e instanceof LoiApi) throw e;
    throw new LoiApi("Không kết nối được máy chủ. Kiểm tra cửa sổ chạy `python -m bim_agent web` còn mở không.");
  }
}

export type MoTaMau = { nhan: string; mo_ta: string };
