// Nút thêm, nhân bản, chia, gộp, xoá cho mục đang chọn.
import { lowerCase } from "../../lib/format";
import { useState } from "react";
import type { ItemAction } from "../../lib/design/actions";
import type { SaveEdits } from "./save";

/** Nút thêm, nhân bản, chia, gộp, xoá cho mục đang chọn. Việc xoá phải bấm hai lần: bản nháp chỉ huỷ được cả loạt. */
export function ItemActions({ actions, save }: { actions: ItemAction[]; save: SaveEdits }) {
  const [confirming, setConfirming] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  if (!actions.length) return null;
  const press = async (h: ItemAction) => {
    setError(null);
    if (h.danger && confirming !== h.label) return setConfirming(h.label);
    setConfirming(null);
    const r = h.run();
    if ("error" in r) return setError(r.error);
    setBusy(true);
    const e = await save(r.ops, r.select);
    setBusy(false);
    if (e) setError(Array.isArray(e) ? e.map((x) => `${x.truong || x.muc} ${x.thong_diep}`).join("; ") : e);
  };
  return (
    <div className="hanh-dong-muc">
      <div className="hang-nut" role="group" aria-label="Thêm, nhân bản, xoá">
        {actions.map((h) => (
          <button
            key={h.label}
            type="button"
            className={`nut nut-nho${h.danger ? " nut-do" : ""}`}
            disabled={busy}
            onClick={() => press(h)}
            onBlur={() => setConfirming(null)}
          >
            {confirming === h.label ? `Bấm lần nữa: ${lowerCase(h.label)}` : h.label}
          </button>
        ))}
      </div>
      {error && (
        <p className="luu-y" role="status">
          {error}
        </p>
      )}
    </div>
  );
}
