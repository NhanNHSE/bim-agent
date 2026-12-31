// Bảng chi phí của bản đang xem: tải, sửa đơn giá, thêm bớt hạng mục ngoài mô hình. Máy chủ tính tiền và trả cả bảng mới.
import { useEffect, useRef, useState } from "react";
import { errorText, getJson, projectApi, sendJson } from "../../api";
import type { CostData, OwnItem, ProjectResult } from "../../lib/project/types";

/** Gửi một lần sửa; trả lời báo lỗi của máy chủ, hoặc null nếu đã lưu. */
type Send<Args extends unknown[]> = (...args: Args) => Promise<string | null>;
export type SavePrices = Send<[changes: Record<string, number | null>]>;
export type OwnItemCommands = {
  add: Send<[item: OwnItem]>;
  edit: Send<[ma: string, changes: Partial<OwnItem>]>;
  remove: Send<[ma: string]>;
};

export function useCosts(projectId: string, result: ProjectResult) {
  const [table, setTable] = useState<CostData | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [reloadCount, setReloadCount] = useState(0);
  const [saving, setSaving] = useState(false);
  const [warnings, setWarnings] = useState<string[]>([]);
  const lastRequest = useRef(0); // chỉ nhận kết quả của lần sửa sau cùng

  useEffect(() => {
    if (!result.da_xuat) return;
    let cancelled = false;
    setLoadError(null);
    getJson<CostData>(projectApi(projectId, `chi-phi/${result.phien_ban}`))
      .then((b) => !cancelled && setTable(b))
      .catch((e: Error) => !cancelled && setLoadError(e.message));
    return () => {
      cancelled = true;
    };
  }, [projectId, result.phien_ban, result.da_xuat, reloadCount]);

  const send = async (path: string, body: unknown, method: string): Promise<string | null> => {
    const request = ++lastRequest.current;
    setSaving(true);
    try {
      const url = projectApi(projectId, `${path}?phien_ban=${result.phien_ban}`);
      const b = await sendJson<CostData>(url, body, method);
      if (request === lastRequest.current && b.dong) {
        setTable(b);
        setWarnings(b.canh_bao ?? []);
      }
      return null;
    } catch (e) {
      return errorText(e);
    } finally {
      if (request === lastRequest.current) setSaving(false);
    }
  };

  const savePrices: SavePrices = (changes) => send("don-gia", { don_gia: changes }, "PUT");
  const ownItems: OwnItemCommands = {
    add: (item) => send("hang-muc", item, "POST"),
    edit: (ma, changes) => send(`hang-muc/${encodeURIComponent(ma)}`, changes, "PUT"),
    remove: (ma) => send(`hang-muc/${encodeURIComponent(ma)}`, {}, "DELETE"),
  };
  return { table, loadError, reload: () => setReloadCount((x) => x + 1), saving, warnings, savePrices, ownItems };
}
