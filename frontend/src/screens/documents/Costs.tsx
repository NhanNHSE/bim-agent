// Thẻ "Khối lượng & chi phí" (bản phác BanVe). Khối lượng đo từ IFC; đơn giá sửa thẳng trong bảng, máy chủ tính lại tiền
// và ghi lại file Excel ngay, không chạy agent.
import { useEffect, useRef, useState } from "react";
import { errorText, getJson, projectApi, sendJson } from "../../api";
import type { CostData, Project, ProjectResult } from "../../lib/project/types";
import { CostSummary } from "./CostSummary";
import { CostTable, type SavePrices } from "./CostTable";
import { NotExported } from "./NotExported";

export default function Costs({ project, result }: { project: Project; result: ProjectResult }) {
  const [table, setTable] = useState<CostData | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [reloadCount, setReloadCount] = useState(0);
  const [saving, setSaving] = useState(false);
  const [warnings, setWarnings] = useState<string[]>([]);
  const lastRequest = useRef(0); // chỉ nhận kết quả của lần sửa sau cùng

  const projectId = project.ma;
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

  const savePrices: SavePrices = async (changes) => {
    const request = ++lastRequest.current;
    setSaving(true);
    try {
      const b = await sendJson<CostData>(
        projectApi(projectId, `don-gia?phien_ban=${result.phien_ban}`),
        { don_gia: changes },
        "PUT",
      );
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

  if (!result.da_xuat) return <NotExported project={project} result={result} what="Bảng khối lượng" />;
  if (loadError)
    return (
      <section className="the khoi chua-xuat">
        <p className="bao-loi">{loadError}</p>
        <button type="button" className="nut nut-nho canh-trai" onClick={() => setReloadCount((x) => x + 1)}>
          Thử lại
        </button>
      </section>
    );
  if (!table || table.phien_ban !== result.phien_ban)
    return (
      <p className="the khoi chu-phu chua-xuat" aria-busy="true">
        Đang tải bảng khối lượng…
      </p>
    );
  return (
    <div className="ba-vung">
      <CostTable table={table} savePrices={savePrices} saving={saving} />
      <CostSummary project={project} table={table} savePrices={savePrices} saving={saving} warnings={warnings} />
    </div>
  );
}
