// Gọi API của máy chủ Python. Lỗi trả về câu tiếng Việt đọc được (trường "loi" phía máy chủ).

export class LoiApi extends Error {
  /** Thân câu trả lời lỗi của máy chủ (vd loi_truong: lỗi từng ô nhập ở màn chuyên sâu). */
  chiTiet: Record<string, unknown> = {};
}

async function doc<T>(r: Response): Promise<T> {
  const body = await r.json().catch(() => ({}));
  if (!r.ok) {
    const e = new LoiApi(body.loi ?? `Máy chủ trả lỗi ${r.status}`);
    e.chiTiet = body;
    throw e;
  }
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
export type CanMau = { ma: string; ten: string; ta: string; anh: string };

/** Gửi nguyên nội dung một file (máy chủ tự đọc và kiểm). */
export async function guiFile<T>(url: string, f: File): Promise<T> {
  try {
    return await doc<T>(await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: f }));
  } catch (e) {
    if (e instanceof LoiApi) throw e;
    throw new LoiApi("Không gửi được file. Kiểm tra cửa sổ chạy `python -m bim_agent web` còn mở không.");
  }
}
