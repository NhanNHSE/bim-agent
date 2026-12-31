// Form thêm hoặc sửa một hạng mục ngoài mô hình. Thêm xong thì form trống lại để gõ tiếp hạng mục khác.
import { useId, useRef, useState, type FormEvent, type ReactNode } from "react";
import { formatNumber, parsePrice, parseQuantity, unitText } from "../../lib/format";
import type { CostSuggestion, OwnItem } from "../../lib/project/types";

const ADD_FORM = "hang-muc-moi"; // đầu id các ô của form thêm; form sửa có thể mở cùng lúc nên dùng id riêng
const UNITS = ["bộ", "cái", "m", "m²", "m³", "khoản"];
type Field = "ten" | "khoi_luong" | "don_vi" | "don_gia";
type Texts = Record<Field, string>;
const EMPTY: Texts = { ten: "", khoi_luong: "", don_vi: "", don_gia: "" };

/** Đưa con trỏ vào form thêm (cuộn bảng tới đó) sau khi form vừa được mở từ nút ở cột bên. */
export const focusOwnItemForm = () => requestAnimationFrame(() => document.getElementById(`${ADD_FORM}-ten`)?.focus());

const toTexts = (x: Omit<CostSuggestion, "ghi_chu"> & { don_gia?: number | null }): Texts => ({
  ten: x.ten,
  khoi_luong: x.khoi_luong === null ? "" : formatNumber(x.khoi_luong, 3),
  don_vi: unitText(x.don_vi),
  don_gia: x.don_gia === null || x.don_gia === undefined ? "" : formatNumber(x.don_gia, 0),
});

/** Đọc các ô: hạng mục gửi được, hoặc lời báo theo từng ô. */
function readItem(t: Texts): { item?: OwnItem; errors: Partial<Texts> } {
  const errors: Partial<Texts> = {};
  const quantity = parseQuantity(t.khoi_luong);
  const price = parsePrice(t.don_gia);
  if (!t.ten.trim()) errors.ten = "Gõ tên hạng mục";
  if (!quantity) errors.khoi_luong = "Gõ số lớn hơn 0, ví dụ 62,5";
  if (!t.don_vi.trim()) errors.don_vi = "Gõ đơn vị";
  if (price === undefined) errors.don_gia = "Gõ số đồng, ví dụ 1.950.000";
  if (Object.keys(errors).length > 0 || !quantity || price === undefined) return { errors };
  return { item: { ten: t.ten, don_vi: t.don_vi, khoi_luong: quantity, don_gia: price }, errors };
}

export function OwnItemForm({ item, suggestions, submit, close }: {
  item?: OwnItem;
  suggestions: CostSuggestion[];
  submit: (item: OwnItem) => Promise<string | null>;
  close: () => void;
}) {
  const editId = useId();
  const id = item ? editId : ADD_FORM;
  const [texts, setTexts] = useState<Texts>(item ? toTexts(item) : EMPTY);
  const [quantityNote, setQuantityNote] = useState("");
  const [errors, setErrors] = useState<Partial<Texts>>({});
  const [problem, setProblem] = useState<string | null>(null);
  const nameInput = useRef<HTMLInputElement>(null);
  const quantityInput = useRef<HTMLInputElement>(null);
  const priceInput = useRef<HTMLInputElement>(null);

  const change = (field: Field, value: string) => {
    setTexts((t) => ({ ...t, [field]: value }));
    setErrors((e) => ({ ...e, [field]: undefined }));
  };
  const fillFrom = (s: CostSuggestion) => {
    setTexts(toTexts(s));
    setQuantityNote(s.ghi_chu);
    setErrors({});
    (s.khoi_luong === null ? quantityInput : priceInput).current?.focus();
  };
  const save = async (e: FormEvent) => {
    e.preventDefault();
    const read = readItem(texts);
    setErrors(read.errors);
    if (!read.item) return;
    const failure = await submit(read.item);
    setProblem(failure);
    if (failure || item) return;
    setTexts(EMPTY);
    setQuantityNote("");
    nameInput.current?.focus();
  };

  const input = (field: Field) => ({
    id: `${id}-${field}`,
    value: texts[field],
    autoComplete: "off",
    "aria-invalid": errors[field] ? true : undefined,
    "aria-describedby": errors[field] ? `${id}-${field}-loi` : undefined,
    onChange: (e: { target: { value: string } }) => change(field, e.target.value),
  });
  return (
    <form
      className="form-hang-muc"
      aria-label={item ? `Sửa ${item.ten}` : "Thêm hạng mục"}
      noValidate
      onSubmit={save}
      onKeyDown={(e) => e.key === "Escape" && close()}
    >
      {suggestions.length > 0 && (
        <div role="group" aria-label="Gợi ý hạng mục" className="hang-chip">
          {suggestions.map((s) => (
            <button key={s.ten} type="button" className="chip" onClick={() => fillFrom(s)}>
              {s.ten}
            </button>
          ))}
        </div>
      )}
      <div className="cac-o">
        <FormField label="Tên hạng mục" id={`${id}-ten`} error={errors.ten}>
          <input ref={nameInput} autoFocus maxLength={120} {...input("ten")} />
        </FormField>
        <FormField label="Số lượng" id={`${id}-khoi_luong`} error={errors.khoi_luong}>
          <input ref={quantityInput} inputMode="decimal" {...input("khoi_luong")} />
        </FormField>
        <FormField label="Đơn vị" id={`${id}-don_vi`} error={errors.don_vi}>
          <input list={`${id}-cac-don-vi`} maxLength={20} {...input("don_vi")} />
          <datalist id={`${id}-cac-don-vi`}>
            {UNITS.map((u) => (
              <option key={u} value={u} />
            ))}
          </datalist>
        </FormField>
        <FormField label="Đơn giá (đồng, chưa thuế)" id={`${id}-don_gia`} error={errors.don_gia}>
          <input ref={priceInput} inputMode="numeric" {...input("don_gia")} />
        </FormField>
      </div>
      {quantityNote && <p className="chu-phu nho-hon">{quantityNote}</p>}
      {problem && (
        <p className="bao-loi" role="alert">
          {problem}
        </p>
      )}
      <div className="hang-nut">
        <button type="submit" className="nut nut-chinh-nho">
          {item ? "Lưu" : "Thêm"}
        </button>
        <button type="button" className="nut" onClick={close}>
          {item ? "Bỏ qua" : "Đóng"}
        </button>
      </div>
    </form>
  );
}

function FormField({ label, id, error, children }: {
  label: string;
  id: string;
  error?: string;
  children: ReactNode;
}) {
  return (
    <div className="o-truong">
      <label htmlFor={id}>{label}</label>
      {children}
      {error && (
        <span id={`${id}-loi`} className="loi-o">
          {error}
        </span>
      )}
    </div>
  );
}
