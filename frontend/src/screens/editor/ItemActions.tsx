// Nút thêm, nhân bản, chia, gộp, xoá cho mục đang chọn. Việc làm được theo vài cách thì hỏi chọn một cách.
import { useEffect, useRef, useState } from "react";
import { itemActions, type ItemAction } from "../../lib/design/actions";
import { movedDoorsText, shiftedDoors } from "../../lib/design/doorDrag";
import { previewDesign, type ActionResult, type Choices } from "../../lib/design/ops";
import type { BanThietKe } from "../../lib/design/types";
import { lowerCase } from "../../lib/format";
import type { SaveEdits } from "./save";

/** Việc xoá phải bấm hai lần. `onNote`: nhận điều cần báo sau khi lưu; màn hình lúc đó đã sang mục mới. */
export function ItemActions({ design, itemKey, save, onNote }: {
  design: BanThietKe; itemKey: string; save: SaveEdits; onNote: (text: string) => void;
}) {
  const [confirming, setConfirming] = useState<string | null>(null);
  const [asking, setAsking] = useState<Choices | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const firstChoice = useRef<HTMLButtonElement>(null);
  useEffect(() => setAsking(null), [design]); // các cách đang hỏi tính trên bản cũ
  useEffect(() => firstChoice.current?.focus(), [asking]);
  const actions = itemActions(design, itemKey);
  if (!actions.length) return null;

  const apply = async (r: ActionResult) => {
    if ("error" in r) return setError(r.error);
    setBusy(true);
    let moved: string[] = [];
    const e = await save(r.ops, r.select, r.movable, (saved) => {
      // cửa vừa thêm mà bị dời thì người dùng không cần biết
      moved = shiftedDoors(previewDesign(design, r.ops), saved).filter((id) => design.cua?.some((c) => c.id === id));
    });
    setBusy(false);
    if (e) return setError(Array.isArray(e) ? e.map((x) => `${x.truong || x.muc} ${x.thong_diep}`).join("; ") : e);
    const note = [r.note, movedDoorsText(moved)].filter(Boolean).join(" ");
    if (note) onNote(note);
  };
  const press = (h: ItemAction) => {
    setError(null);
    setAsking(null);
    if (h.danger && confirming !== h.label) return setConfirming(h.label);
    setConfirming(null);
    const r = h.run();
    return "choices" in r ? setAsking(r) : void apply(r);
  };
  const choose = (run: () => ActionResult) => {
    setAsking(null);
    void apply(run());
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
      {asking && (
        <div className="hoi-cach" role="group" aria-labelledby="hoi-cach">
          <p id="hoi-cach">{asking.question}</p>
          <div className="hang-nut">
            {asking.choices.map((c, i) => (
              <button
                key={c.label}
                ref={i === 0 ? firstChoice : undefined}
                type="button"
                className="nut nut-nho"
                onClick={() => choose(c.run)}
              >
                {c.label}
              </button>
            ))}
            <button type="button" className="nut-chu" onClick={() => setAsking(null)}>
              Thôi
            </button>
          </div>
        </div>
      )}
      {error && (
        <p className="luu-y" role="status">
          {error}
        </p>
      )}
    </div>
  );
}
