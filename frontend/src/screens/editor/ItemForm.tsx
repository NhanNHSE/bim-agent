// Ô sửa thông số của một mục, sinh từ khuôn mẫu của máy chủ.
import { lowerCase } from "../../lib/format";
import { useState } from "react";
import { editFieldOp, readField } from "../../lib/design/fields";
import { sameKindDoors } from "../../lib/design/items";
import type { ActionResult } from "../../lib/design/ops";
import type { BanThietKe, Cua, EditorForm, FormField } from "../../lib/design/types";
import { MultiField, NumberField, SelectField, TextField, ToggleField } from "./fields";
import { saveEdit, type FieldError, type SaveEdits } from "./save";

function choicesFor(f: FormField, it: Record<string, unknown>, design: BanThietKe): [string, string][] {
  if (f.lua_chon_theo) return f.lua_chon_theo[String(it.loai)] ?? [];
  if (f.lua_chon) return f.lua_chon;
  if (f.tham_chieu === "tang") return design.tang.filter((t) => t.id !== it.id).map((t) => [t.id, t.ten]);
  if (f.tham_chieu === "phong_cung_tang")
    return design.phong.filter((p) => p.tang === it.tang && p.id !== it.id).map((p) => [p.id, p.ten]);
  return [];
}

export function ItemForm({
  muc,
  it,
  design,
  form,
  save,
  editFor,
  onNote,
}: {
  muc: string;
  it: Record<string, unknown>;
  design: BanThietKe;
  form: EditorForm;
  save: SaveEdits;
  editFor?: (fieldKey: string, value: unknown) => ActionResult | null; // ô mà đổi số thì kéo theo mục khác
  onNote?: (text: string) => void;
}) {
  const [errors, setErrors] = useState<FieldError[]>([]);
  const [wholeRow, setWholeRow] = useState(false);
  const id = it.id as string | undefined;
  const siblings = muc === "cua" ? sameKindDoors(design, it as unknown as Cua) : [];

  const saveField = (fieldKey: string) => async (v: unknown) => {
    const edit = editFor?.(fieldKey, v);
    if (edit) {
      if ("error" in edit) return edit.error;
      const { problem, note } = await saveEdit(save, design, { ...edit, select: undefined });
      if (note && !problem) onNote?.(note);
      return problem;
    }
    const ids = wholeRow && siblings.length ? [id!, ...siblings.map((c) => c.id)] : [id];
    const r = await save(ids.map((x) => editFieldOp(muc, x, fieldKey, v)));
    if (Array.isArray(r)) {
      setErrors(r);
      return r.find((x) => x.truong === fieldKey)?.thong_diep ?? r[0]?.thong_diep ?? "Chưa lưu được";
    }
    setErrors([]);
    return r;
  };
  const fields = form.muc[muc]?.truong ?? [];
  const storeyName =
    muc === "cua"
      ? design.tang.find((t) => t.id === design.phong.find((p) => p.id === it.phong)?.tang)?.ten
      : undefined;
  return (
    <div className="luoi-o">
      {fields.map((f) => {
        const inputId = `o-${muc}-${id ?? "chung"}-${f.khoa.replace(".", "-")}`;
        const v = readField(it, f.khoa);
        const fieldError = errors.find((x) => x.truong === f.khoa)?.thong_diep;
        const props = { f, v, id: inputId, save: saveField(f.khoa) };
        if (f.kieu === "so") return <NumberField key={f.khoa} {...props} error={fieldError} />;
        if (f.kieu === "chu") return <TextField key={f.khoa} {...props} error={fieldError} />;
        if (f.kieu === "bat") return <ToggleField key={f.khoa} {...props} />;
        if (f.kieu === "nhieu") return <MultiField key={f.khoa} {...props} options={choicesFor(f, it, design)} />;
        return <SelectField key={f.khoa} {...props} options={choicesFor(f, it, design)} error={fieldError} />;
      })}
      {siblings.length > 0 && (
        <label className="hop-chon ca-dong">
          <input type="checkbox" checked={wholeRow} onChange={(e) => setWholeRow(e.target.checked)} />
          Áp dụng cho cả {siblings.length + 1} {lowerCase(form.ten_loai_cua[String(it.loai)] ?? "cửa")} cùng
          kiểu ở {lowerCase(storeyName ?? "")} ({[id, ...siblings.map((c) => c.id)].join(", ")})
        </label>
      )}
    </div>
  );
}
