// Thẻ "Khối lượng & chi phí" (bản phác BanVe). Khối lượng đo từ IFC; đơn giá sửa thẳng trong bảng, hạng mục ngoài mô hình
// tự thêm ở cuối bảng. Máy chủ tính lại tiền và ghi lại file Excel ngay, không chạy agent.
import { useState } from "react";
import type { Project, ProjectResult } from "../../lib/project/types";
import { CostSummary } from "./CostSummary";
import { CostTable } from "./CostTable";
import { NotExported } from "./NotExported";
import { focusOwnItemForm } from "./OwnItemForm";
import { useCosts } from "./useCosts";

export default function Costs({ project, result }: { project: Project; result: ProjectResult }) {
  const { table, loadError, reload, saving, warnings, savePrices, ownItems } = useCosts(project.ma, result);
  const [adding, setAdding] = useState(false); // form thêm hạng mục đang mở

  if (!result.da_xuat) return <NotExported project={project} result={result} what="Bảng khối lượng" />;
  if (loadError)
    return (
      <section className="the khoi chua-xuat">
        <p className="bao-loi">{loadError}</p>
        <button type="button" className="nut nut-nho canh-trai" onClick={reload}>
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
      <CostTable
        table={table}
        savePrices={savePrices}
        ownItems={ownItems}
        adding={adding}
        setAdding={setAdding}
        saving={saving}
      />
      <CostSummary
        project={project}
        table={table}
        savePrices={savePrices}
        openAddForm={() => {
          setAdding(true);
          focusOwnItemForm();
        }}
        saving={saving}
        warnings={warnings}
      />
    </div>
  );
}
