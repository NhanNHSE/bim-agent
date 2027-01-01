// Sửa khối nhà: ô nhập và hình khu đất, kéo khối trên hình để dời. Nhà nhiều khối thì chọn dời riêng khối này hay cả nhà;
// ô x, y cũng theo lựa chọn đó.
import { useMemo, useRef, useState } from "react";
import { blockFieldEdit, moveOptions, slidingHint } from "../../lib/design/moveBlock";
import type { BanThietKe, EditorForm, Khoi } from "../../lib/design/types";
import { blockTarget } from "./blockTarget";
import { ItemForm } from "./ItemForm";
import { PlanPreview } from "./PlanPreview";
import type { SaveEdits } from "./save";
import { usePlanDrag } from "./usePlanDrag";

const nothing = () => undefined;

export function BlockEditor({ block, design, form, locked, save, onNote }: {
  block: Khoi;
  design: BanThietKe;
  form: EditorForm;
  locked: boolean;
  save: SaveEdits;
  onNote: (text: string) => void;
}) {
  const svgRef = useRef<SVGSVGElement>(null);
  const [wantsWhole, setWantsWhole] = useState(false);
  const { whole, alone } = useMemo(() => moveOptions(design, block), [design, block]);
  const single = alone && !("error" in alone) ? alone : null;
  const range = wantsWhole || !single ? whole : single;
  const { shown, drag, saving, notice, clearNotice, status, isMoving, events } =
    usePlanDrag({ design, svgRef, locked, save, onSelect: nothing });

  const pick = (wholeHouse: boolean) => {
    clearNotice();
    setWantsWhole(wholeHouse);
  };
  const hint = locked ? "Đang có việc chạy nên chưa sửa được."
    : alone && "error" in alone ? alone.error
    : range === single ? slidingHint(range)
    : "Kéo khối trên hình, hoặc dùng phím mũi tên, để dời nhà cùng mọi thứ trong đó.";
  const failed = drag?.problem?.() != null;
  return (
    <>
      <div className="cot-o">
        <ItemForm
          muc="khoi"
          it={block as unknown as Record<string, unknown>}
          design={design}
          form={form}
          save={save}
          editFor={(key, value) => blockFieldEdit(design, block, range, key, value)}
          onNote={onNote}
        />
      </div>
      <div className="doi-khoi">
        {alone && (
          <div role="group" aria-label="Dời những gì" className="nhom-xem">
            <button type="button" aria-pressed={range === single} disabled={!single} onClick={() => pick(false)}>
              Chỉ khối này
            </button>
            <button type="button" aria-pressed={range === whole} onClick={() => pick(true)}>
              Cả nhà
            </button>
          </div>
        )}
        <PlanPreview
          design={shown}
          selected={block.id}
          moving={{
            svgRef,
            blocks: range.unit.items.khoi.map((k) => k.id),
            from: isMoving || drag ? range.unit.items.khoi : [],
            locked,
            failed,
            label: range.unit.items.khoi.length > 1 ? "Dời cả nhà" : `Dời khối ${block.id}`,
            events: events(blockTarget(design, range)),
          }}
        />
        <p className={`trang-thai-keo${notice?.isError || failed ? " bao-loi" : ""}`} role="status">
          {saving ? "Đang lưu và kiểm tra nhanh…" : status || notice?.text || hint}
        </p>
      </div>
    </>
  );
}
