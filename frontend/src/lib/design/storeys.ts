// Tầng và khối: nhân bản tầng, xoá tầng, xoá khối; mái, vách kính, lam của khối.
import { standsAlone } from "./blockGroups";
import { isExteriorDoor } from "./doors";
import {
  blockOnStorey, isInside, overlaps, roomOfDoor, sharedSpan, sideLine, SIDES, storeyIndex, type Side,
} from "./geometry";
import { groundStoreyId } from "./items";
import { addOp, deleteOp, editOp, idGenerator, uniqueName, type ActionResult } from "./ops";
import { deleteRoomsOps } from "./rooms";
import type { BanThietKe, Cua, EditOp, Khoi, Phong } from "./types";

/** Thêm một tầng ngay trên tầng này, chép phòng, cửa, ban công, cột. Khối và mái đang dừng ở tầng này nâng lên theo. */
export function copyStorey(design: BanThietKe, id: string): ActionResult {
  const i = storeyIndex(design, id);
  const t = design.tang[i];
  if (t.ham) return { error: "Chưa nhân bản được tầng hầm." };
  const newId = idGenerator(design);
  const added = { ...t, id: newId(t.id), ten: uniqueName(t.ten, design.tang.map((x) => x.ten)) };
  const ops: EditOp[] = [
    { lam: "thay", muc: "tang", gia_tri: [...design.tang.slice(0, i + 1), added, ...design.tang.slice(i + 1)] },
  ];
  // lòng khối thông tầng (xưởng) ở tầng trên là khoảng trống: chỉ chép phòng đứng trên sàn thật
  // nhà phụ đứng rời thì vẫn một tầng
  const floors = design.khoi.filter((k) => !k.thong_tang && !standsAlone(k) && blockOnStorey(k, i, design));
  const phong = design.phong.filter((p) => p.tang === id && floors.some((k) => isInside(p.hcn, k.hcn)));
  const isGroundStorey = id === groundStoreyId(design);
  const roomIds = new Map(phong.map((p) => [p.id, newId(p.id)]));
  for (const p of phong) {
    const x: Phong = { ...p, id: roomIds.get(p.id)!, tang: added.id };
    if (p.mo_thong) x.mo_thong = p.mo_thong.map((o) => roomIds.get(o) ?? o);
    ops.push(addOp("phong", x));
  }
  for (const c of design.cua ?? []) {
    const opensToYard = isGroundStorey && c.loai === "cua_di" && isExteriorDoor(design, c);
    if (roomIds.has(c.phong) && !opensToYard)
      ops.push(addOp("cua", { ...c, id: newId(c.id), phong: roomIds.get(c.phong)! }));
  }
  // sảnh tầng 1, cửa ra sân và sân thượng nằm trên mái tầng dưới không lặp lại ở tầng mới; cột đỡ ban công tầng trên
  // thì nối thêm một đốt cho ban công đã nâng lên
  if (isGroundStorey) {
    const above = (design.ban_cong ?? []).filter((b) => b.tang === design.tang[i + 1]?.id);
    const supports = (x: number, y: number) =>
      above.some(({ hcn: h }) => h.x <= x && x <= h.x + h.rong && h.y <= y && y <= h.y + h.sau);
    for (const c of (design.cot ?? []).filter((x) => x.tang === id && supports(x.x, x.y)))
      ops.push(addOp("cot", { ...c, id: newId(c.id), tang: added.id }));
  } else {
    for (const b of (design.ban_cong ?? []).filter((x) => x.tang === id && x.co_san !== false))
      ops.push(addOp("ban_cong", { ...b, id: newId(b.id), tang: added.id }));
    for (const c of (design.cot ?? []).filter((x) => x.tang === id))
      ops.push(addOp("cot", { ...c, id: newId(c.id), tang: added.id }));
  }
  const raised = design.khoi.filter((x) => x.den_tang === id && !standsAlone(x));
  for (const k of raised) ops.push(editOp("khoi", k.id, { den_tang: added.id }));
  const outbuildings = design.khoi.filter(standsAlone);
  for (const m of (design.mai ?? []).filter((x) => x.tren_tang === id && !outbuildings.some((k) => overlaps(x.hcn, k.hcn))))
    ops.push(editOp("mai", m.id, { tren_tang: added.id }));
  for (const muc of ["vach_kinh", "lam"] as const)
    for (const v of (design[muc] ?? []).filter((x) => x.den_tang === id))
      ops.push(editOp(muc, v.id, { den_tang: added.id }));
  return { ops, select: added.id };
}

export function deleteStorey(design: BanThietKe, id: string): ActionResult {
  const i = storeyIndex(design, id);
  if (design.tang.filter((t) => !t.ham).length === 1 && !design.tang[i].ham)
    return { error: "Nhà phải còn ít nhất một tầng trên mặt đất." };
  const followers = design.tang.filter((t) => t.giong_tang === id);
  if (followers.length) {
    const names = followers.map((t) => t.ten).join(", ");
    return { error: `${names} đang lấy phòng theo tầng này nên chưa xoá được. Xoá các tầng đó trước.` };
  }
  const ops: EditOp[] = [];
  const phong = design.phong.filter((p) => p.tang === id);
  if (phong.length === design.phong.length) return { error: "Mọi phòng đều ở tầng này nên không xoá được." };
  ops.push(...deleteRoomsOps(design, phong));
  for (const b of (design.ban_cong ?? []).filter((x) => x.tang === id)) ops.push(deleteOp("ban_cong", b.id));
  for (const c of (design.cot ?? []).filter((x) => x.tang === id)) ops.push(deleteOp("cot", c.id));
  for (const d of (design.doc_xe ?? []).filter((x) => x.tang === id)) ops.push(deleteOp("doc_xe", d.id));
  const below = design.tang[i - 1]?.id;
  const above = design.tang[i + 1]?.id;
  const removedBlocks = design.khoi.filter((k) => k.tu_tang === id && k.den_tang === id);
  if (removedBlocks.length === design.khoi.length)
    return { error: "Khối nhà nào cũng chỉ có tầng này nên không xoá được." };
  const removedIds = new Set(removedBlocks.map((k) => k.id));
  // mái đặt trên tầng bị xoá: hạ xuống tầng dưới cùng khối, hoặc bỏ nếu cả khối dưới nó bị bỏ
  for (const m of (design.mai ?? []).filter((x) => x.tren_tang === id)) {
    const lostBlock = !below || removedBlocks.some((k) => isInside(m.hcn, k.hcn));
    ops.push(lostBlock ? deleteOp("mai", m.id) : editOp("mai", m.id, { tren_tang: below }));
  }
  for (const muc of ["vach_kinh", "lam"] as const)
    for (const v of design[muc] ?? []) {
      if (removedIds.has(v.khoi) || (v.tu_tang === id && v.den_tang === id)) ops.push(deleteOp(muc, v.id));
      else if (v.tu_tang === id) ops.push(editOp(muc, v.id, { tu_tang: above }));
      else if (v.den_tang === id) ops.push(editOp(muc, v.id, { den_tang: below }));
    }
  for (const c of (design.cau_truc ?? []).filter((x) => removedIds.has(x.khoi))) ops.push(deleteOp("cau_truc", c.id));
  for (const k of design.khoi) {
    if (removedIds.has(k.id)) ops.push(deleteOp("khoi", k.id));
    else if (k.tu_tang === id) ops.push(editOp("khoi", k.id, { tu_tang: above }));
    else if (k.den_tang === id) ops.push(editOp("khoi", k.id, { den_tang: below }));
  }
  ops.push(deleteOp("tang", id));
  return { ops, select: below ?? above };
}

/** Xoá khối cùng mọi thứ chỉ thuộc về nó: phòng nằm gọn trong khối, cửa, mái, vách kính, lam, cầu trục. */
export function deleteBlock(design: BanThietKe, k: Khoi): ActionResult {
  if (design.khoi.length === 1) return { error: "Nhà phải còn ít nhất một khối." };
  const phong = design.phong.filter((p) => {
    const i = storeyIndex(design, p.tang);
    if (!blockOnStorey(k, i, design) || !isInside(p.hcn, k.hcn)) return false;
    // khối khác cũng đỡ được phòng này thì giữ lại
    const otherFloors = design.khoi.filter(
      (o) => o.id !== k.id && blockOnStorey(o, i, design) && (!o.thong_tang || o.tu_tang === p.tang),
    );
    return !otherFloors.some((o) => isInside(p.hcn, o.hcn));
  });
  const remaining = design.phong.filter((p) => !phong.includes(p));
  const sample = design.tang.find(
    (t) => design.tang.some((x) => x.giong_tang === t.id) && !remaining.some((p) => p.tang === t.id),
  );
  if (sample) return { error: `Các tầng điển hình lấy phòng của ${sample.ten} trong khối này nên chưa xoá được.` };
  if (phong.length === design.phong.length) return { error: "Mọi phòng đều nằm trong khối này nên không xoá được." };
  const ops = deleteRoomsOps(design, phong);
  for (const m of (design.mai ?? []).filter((x) => x.tren_tang === k.den_tang && isInside(x.hcn, k.hcn)))
    ops.push(deleteOp("mai", m.id));
  for (const muc of ["vach_kinh", "lam", "cau_truc"] as const)
    for (const v of (design[muc] ?? []).filter((x) => x.khoi === k.id)) ops.push(deleteOp(muc, v.id));
  ops.push(deleteOp("khoi", k.id));
  return { ops, select: design.khoi.find((x) => x.id !== k.id)!.id };
}

/** Mặt của khối không giáp khối nào khác (cùng tầng). */
const openSides = (design: BanThietKe, k: Khoi) => {
  const [a, b] = [storeyIndex(design, k.tu_tang), storeyIndex(design, k.den_tang)];
  const neighbours = design.khoi.filter(
    (o) => o.id !== k.id && storeyIndex(design, o.tu_tang) <= b && storeyIndex(design, o.den_tang) >= a,
  );
  return SIDES.filter((c) => !neighbours.some((o) => sharedSpan(k.hcn, c, o.hcn)));
};

/** Thêm vách kính hay lam vào một mặt còn trống của khối. */
export function addFacade(design: BanThietKe, k: Khoi, muc: "vach_kinh" | "lam"): ActionResult {
  const facadeName = muc === "lam" ? "lam che nắng" : "vách kính";
  const taken = (design[muc] ?? []).filter((v) => v.khoi === k.id).map((v) => v.canh);
  const freeSides = openSides(design, k).filter((c) => !taken.includes(c));
  if (!freeSides.length) return { error: `Mặt ngoài nào của khối này cũng đã có ${facadeName} hoặc giáp khối khác.` };
  const hasDoor = (c: Side, loai: Cua["loai"]) =>
    (design.cua ?? []).some((x) => {
      const p = roomOfDoor(design, x);
      if (!p || x.loai !== loai || x.canh !== c || !isInside(p.hcn, k.hcn)) return false;
      return Math.abs(sideLine(p.hcn, c) - sideLine(k.hcn, c)) < 1e-3;
    });
  // vách kính không chung mặt với cửa sổ; lam không che cửa đi
  const allowed = freeSides.filter((c) => !hasDoor(c, muc === "lam" ? "cua_di" : "cua_so"));
  const chosen = allowed.find((c) => !hasDoor(c, "cua_di")) ?? allowed[0];
  if (!chosen)
    return {
      error:
        muc === "lam"
          ? "Mặt nào của khối này cũng có cửa đi, lam sẽ che mất lối ra."
          : "Mặt nào của khối này cũng đang có cửa sổ. Xoá cửa sổ ở một mặt rồi thêm vách kính vào đó.",
    };
  const id = idGenerator(design)((design[muc] ?? [])[0]?.id ?? (muc === "lam" ? "LAM0" : "VK0"));
  return { ops: [addOp(muc, { id, khoi: k.id, canh: chosen })], select: id };
}

export const hasRoof = (design: BanThietKe, k: Khoi) =>
  (design.mai ?? []).some((m) => m.tren_tang === k.den_tang && overlaps(m.hcn, k.hcn));

export function addRoof(design: BanThietKe, k: Khoi): ActionResult {
  const sample = (design.mai ?? [])[0];
  const id = idGenerator(design)(sample?.id ?? "M0");
  return {
    ops: [
      addOp("mai", {
        id,
        kieu: sample?.kieu ?? "bang",
        hcn: { ...k.hcn },
        tren_tang: k.den_tang,
        ...(sample?.doc_deg ? { doc_deg: sample.doc_deg } : {}),
      }),
    ],
    select: id,
  };
}
