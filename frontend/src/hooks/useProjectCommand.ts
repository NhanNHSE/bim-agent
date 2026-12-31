// Gửi một lệnh cho dự án (dừng, chạy tiếp, nhắn, hoàn tác…) kèm trạng thái đang gửi và lời báo lỗi.
import { useState } from "react";
import { errorText, projectApi, sendJson } from "../api";

export function useProjectCommand(projectId: string) {
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const send = async (path: string, data: unknown = {}): Promise<boolean> => {
    setSending(true);
    setError(null);
    try {
      await sendJson(projectApi(projectId, path), data);
      return true;
    } catch (e) {
      setError(errorText(e));
      return false;
    } finally {
      setSending(false);
    }
  };
  return { sending, error, send };
}
