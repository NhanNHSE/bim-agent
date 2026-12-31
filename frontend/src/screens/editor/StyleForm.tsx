// Sửa phong cách: gói và vật liệu từng vai trò.
import { useState } from "react";
import { editFieldOp } from "../../lib/design/fields";
import type { BanThietKe, EditOp, EditorForm } from "../../lib/design/types";
import type { SaveEdits } from "./save";

export function StyleForm({ design, form, save }: { design: BanThietKe; form: EditorForm; save: SaveEdits }) {
  const pack = design.phong_cach?.goi ?? "tan_co_dien";
  const overrides = design.phong_cach?.vat_lieu ?? {};
  const defaults = form.phong_cach.vai_tro[pack] ?? {};
  const [error, setError] = useState<string | null>(null);
  const send = async (ops: EditOp[]) => {
    const r = await save(ops);
    setError(Array.isArray(r) ? r.map((x) => x.thong_diep).join("; ") : r);
  };
  return (
    <div className="luoi-o">
      <div className="o-truong">
        <label htmlFor="o-goi">Gói phong cách</label>
        <select
          id="o-goi"
          value={pack}
          onChange={(e) => send([editFieldOp("phong_cach", undefined, "goi", e.target.value)])}
        >
          {form.phong_cach.goi.map(([k, n]) => (
            <option key={k} value={k}>
              {n}
            </option>
          ))}
        </select>
      </div>
      {Object.keys(defaults).map((role) => {
        const v = overrides[role] ?? defaults[role];
        return (
          <div className="o-truong" key={role}>
            <label htmlFor={`o-vl-${role}`}>
              {form.phong_cach.nhan_vai_tro[role] ?? role}
              {overrides[role] && overrides[role] !== defaults[role] && <span className="da-doi"> · đã đổi</span>}
            </label>
            <select
              id={`o-vl-${role}`}
              value={v}
              onChange={(e) => {
                const x = e.target.value;
                // chọn lại vật liệu mặc định của gói = bỏ phần đổi riêng
                const value = x === defaults[role] ? (overrides[role] ? null : undefined) : x;
                if (value !== undefined) send([editFieldOp("phong_cach", undefined, `vat_lieu.${role}`, value)]);
              }}
            >
              {form.phong_cach.vat_lieu.map(([k, n]) => (
                <option key={k} value={k}>
                  {n}
                  {k === defaults[role] ? " (mặc định)" : ""}
                </option>
              ))}
            </select>
          </div>
        );
      })}
      {error && <p className="loi-o ca-dong">{error}</p>}
    </div>
  );
}
