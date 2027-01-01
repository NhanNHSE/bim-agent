// Khung giữa: mục đang chọn (tên, nút việc, thông số hay dạng mã, hình minh hoạ) và kiểm tra nhanh.
import { useState } from "react";
import { findItem } from "../../lib/design/items";
import { itemTitle, locationText } from "../../lib/design/labels";
import type { BanThietKe, DesignState, EditorForm } from "../../lib/design/types";
import { BlockEditor } from "./BlockEditor";
import { DoorPreview } from "./DoorPreview";
import { DraftBar, QuickCheckPanel } from "./DraftStatus";
import { ItemActions } from "./ItemActions";
import { ItemForm } from "./ItemForm";
import { PlanPreview } from "./PlanPreview";
import type { SaveEdits } from "./save";
import { StyleForm } from "./StyleForm";

const ON_PLAN = ["mai", "bac", "doc_xe", "khu_dat"]; // mục minh hoạ bằng mặt bằng của tầng chứa nó

function SharedItemInfo({ muc, design }: { muc: string; design: BanThietKe }) {
  if (muc === "gia_dinh")
    return (design.gia_dinh ?? []).length ? (
      <ul className="ds-thay-doi">
        {(design.gia_dinh ?? []).map((g, i) => (
          <li key={i}>{g}</li>
        ))}
      </ul>
    ) : (
      <p className="chu-phu nho">Agent không phải tự quyết điều gì.</p>
    );
  return (
    <p className="nho chu-dam">
      Khung bê tông cốt thép tự sinh từ mặt bằng: cột ở góc phòng và giao tường, dầm theo tường, móng đơn dưới cột, cạnh
      ngắn mỗi ô sàn không quá 8 m. Không sửa trực tiếp ở đây: đổi phòng hay khối thì khung tự sinh lại khi dựng. Cần
      kỹ sư có chứng chỉ kiểm tra.
    </p>
  );
}

export function ItemPanel({
  itemKey,
  state,
  form,
  save,
  note,
  onNote,
  projectId,
  onDiscard,
}: {
  itemKey: string;
  state: DesignState;
  form: EditorForm;
  save: SaveEdits;
  note: string | null;
  onNote: (text: string) => void;
  projectId: string;
  onDiscard: () => Promise<void>;
}) {
  const [showCode, setShowCode] = useState(false);
  const design = state.ban_thiet_ke!;
  const item = findItem(itemKey, design);
  if (!item) return <p className="chu-phu">Mục này không còn trong bản thiết kế.</p>;
  const title = itemTitle(item, form);
  const detail = locationText(item, design, form);
  const editable = item.muc in form.muc || item.muc === "phong_cach";
  const json = item.muc === "ket_cau" ? null : JSON.stringify(item.it, null, 2);
  return (
    <section className="the khoi sua-muc" aria-labelledby="ten-muc">
      <div className="dau-sua">
        <div className="cot-ten">
          <h2 id="ten-muc">{title}</h2>
          {detail && <span className="chu-phu nho">{detail}</span>}
        </div>
        {json && (
          <div role="group" aria-label="Cách xem" className="nhom-xem">
            <button type="button" aria-pressed={!showCode} onClick={() => setShowCode(false)}>
              Thông số
            </button>
            <button type="button" aria-pressed={showCode} onClick={() => setShowCode(true)}>
              Xem dạng mã
            </button>
          </div>
        )}
      </div>
      {note && <p className="luu-y" role="status">{note}</p>}
      {!state.khoa && <ItemActions design={design} itemKey={itemKey} save={save} onNote={onNote} />}
      {showCode && json ? (
        <>
          <pre className="ma-json" tabIndex={0} aria-label={`Dữ liệu của ${title}`}>
            {json}
          </pre>
          <span className="chu-phu nho">
            Đây đúng là dữ liệu agent đọc và sửa. Mô hình 3D, bản vẽ và khối lượng đều dựng lại từ đây.
          </span>
        </>
      ) : item.muc === "khoi" ? (
        <div className="hai-cot-sua">
          <BlockEditor block={item.it} design={design} form={form} locked={!!state.khoa} save={save} onNote={onNote} />
        </div>
      ) : (
        <div className="hai-cot-sua">
          <div className="cot-o">
            {item.muc === "phong_cach" ? (
              <StyleForm design={design} form={form} save={save} />
            ) : editable ? (
              <ItemForm
                key={itemKey}
                muc={item.muc}
                it={item.it as Record<string, unknown>}
                design={design}
                form={form}
                save={save}
              />
            ) : (
              <SharedItemInfo muc={item.muc} design={design} />
            )}
          </div>
          {item.muc === "cua" && <DoorPreview door={item.it} />}
          {ON_PLAN.includes(item.muc) && <PlanPreview design={design} selected={itemKey} />}
        </div>
      )}
      {state.kiem_tra && <QuickCheckPanel check={state.kiem_tra} hasDraft={!!state.nhap} itemKey={itemKey} />}
      {state.nhap ? (
        <DraftBar projectId={projectId} state={state} onDiscard={onDiscard} />
      ) : (
        <p className="chu-phu nho">
          Sửa một ô rồi nhấn Enter hoặc bấm ra ngoài: thay đổi lưu thành bản nháp và được kiểm tra nhanh ngay. Bản đã
          giao chỉ đổi khi bạn bấm "Kiểm tra đầy đủ và dựng lại".
        </p>
      )}
    </section>
  );
}
