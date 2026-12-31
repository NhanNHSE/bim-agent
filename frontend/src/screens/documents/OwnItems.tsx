// Phần "Hạng mục tự thêm" ở cuối bảng chi phí: cổng, tường rào, sân vườn… những thứ không có trong mô hình 3D.
import { useState, type ReactNode } from "react";
import { unusedSuggestions } from "../../lib/project/text";
import type { CostData, CostLine } from "../../lib/project/types";
import { CostRow, SectionHeader } from "./CostRow";
import { OwnItemForm } from "./OwnItemForm";
import type { OwnItemCommands } from "./useCosts";

export function OwnItems({ table, commands, adding, setAdding }: {
  table: CostData;
  commands: OwnItemCommands;
  adding: boolean;
  setAdding: (open: boolean) => void;
}) {
  const [editing, setEditing] = useState<string | null>(null); // mã hạng mục đang mở form sửa
  const items = table.dong.filter((r) => r.tu_them);
  return (
    <div role="rowgroup">
      <SectionHeader name="Hạng mục tự thêm" subtotal={items.reduce((sum, r) => sum + r.thanh_tien, 0)} />
      {items.map((r) =>
        editing === r.ma ? (
          <FormRow key={r.ma}>
            <OwnItemForm
              item={r}
              suggestions={[]}
              submit={async (item) => {
                const problem = await commands.edit(r.ma, item);
                if (!problem) setEditing(null);
                return problem;
              }}
              close={() => setEditing(null)}
            />
          </FormRow>
        ) : (
          <CostRow
            key={r.ma}
            r={r}
            note={<RowButtons r={r} edit={() => setEditing(r.ma)} remove={() => commands.remove(r.ma)} />}
            savePrice={(v) => commands.edit(r.ma, { don_gia: v })}
          />
        ),
      )}
      <FormRow>
        {adding ? (
          <OwnItemForm
            suggestions={unusedSuggestions(table.goi_y_them, items)}
            submit={commands.add}
            close={() => setAdding(false)}
          />
        ) : (
          <div className="them-hang-muc">
            <button type="button" className="nut nut-nho" onClick={() => setAdding(true)}>
              Thêm hạng mục
            </button>
            {items.length === 0 && (
              <span className="chu-phu nho">Cổng, tường rào, sân vườn… những thứ không có trong mô hình 3D.</span>
            )}
          </div>
        )}
      </FormRow>
    </div>
  );
}

function FormRow({ children }: { children: ReactNode }) {
  return (
    <div role="row">
      <div role="cell" className="o-form-hm">
        {children}
      </div>
    </div>
  );
}

function RowButtons({ r, edit, remove }: { r: CostLine; edit: () => void; remove: () => Promise<string | null> }) {
  const [confirming, setConfirming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  return (
    <span className="nut-hang-muc">
      <button type="button" className="nut-chu" aria-label={`Sửa ${r.ten}`} onClick={edit}>
        Sửa
      </button>
      <button
        type="button"
        className="nut-chu"
        aria-label={confirming ? `Bấm lần nữa để xoá ${r.ten}` : `Xoá ${r.ten}`}
        onClick={async () => (confirming ? setError(await remove()) : setConfirming(true))}
        onBlur={() => setConfirming(false)}
      >
        {confirming ? "Bấm lần nữa để xoá" : "Xoá"}
      </button>
      {error && <span className="loi-o">{error}</span>}
    </span>
  );
}
