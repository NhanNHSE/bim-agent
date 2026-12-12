// Theo dõi một dự án trực tiếp: máy chủ gửi ảnh chụp mới qua Server-Sent Events mỗi khi file của dự án đổi.
import { useEffect, useState } from "react";
import { layJson } from "../api";
import type { DuAn } from "./du-an";

export function useDuAn(ma: string): { duAn: DuAn | null; loi: string | null; matKetNoi: boolean } {
  const [duAn, setDuAn] = useState<DuAn | null>(null);
  const [loi, setLoi] = useState<string | null>(null);
  const [matKetNoi, setMatKetNoi] = useState(false);

  useEffect(() => {
    setDuAn(null);
    setLoi(null);
    const url = `/api/du-an/${encodeURIComponent(ma)}`;
    const es = new EventSource(`${url}/su-kien`);
    es.addEventListener("du-an", (e) => {
      setDuAn(JSON.parse((e as MessageEvent<string>).data) as DuAn);
      setMatKetNoi(false);
    });
    es.onerror = () => {
      if (es.readyState === EventSource.CLOSED) {
        // Máy chủ từ chối hẳn (vd không có dự án): hỏi API thường để có câu lỗi đọc được.
        layJson<DuAn>(url).then(setDuAn, (err: Error) => setLoi(err.message));
      } else {
        setMatKetNoi(true); // trình duyệt tự kết nối lại
      }
    };
    return () => es.close();
  }, [ma]);

  return { duAn, loi, matKetNoi };
}
