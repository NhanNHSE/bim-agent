// Gửi một lệnh cho dự án (dừng, chạy tiếp, nhắn, hoàn tác…) kèm trạng thái đang gửi và lời báo lỗi.
import { useState } from "react";
import { guiJson, LoiApi } from "../api";

export function useHanhDong(ma: string) {
  const [dangGui, setDangGui] = useState(false);
  const [loi, setLoi] = useState<string | null>(null);
  const gui = async (duong: string, data: unknown = {}): Promise<boolean> => {
    setDangGui(true);
    setLoi(null);
    try {
      await guiJson(`/api/du-an/${encodeURIComponent(ma)}/${duong}`, data);
      return true;
    } catch (e) {
      setLoi(e instanceof LoiApi ? e.message : String(e));
      return false;
    } finally {
      setDangGui(false);
    }
  };
  return { dangGui, loi, gui };
}
