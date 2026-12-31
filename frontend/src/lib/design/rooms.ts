// Phòng: chia đôi, gộp, xoá. Phòng của một tầng lát kín mặt bằng nên phòng mới sinh ra bằng cách chia đôi một phòng, bỏ
// phòng thì gộp vào phòng bên cạnh. Kiểm tra nhanh của máy chủ vẫn là nơi quyết định đúng sai.
import { DOOR_GAP, doorTemplate, newDoor, spanOnLine } from "./doors";
import {
  doorCenter, EPS, isHorizontal, OPPOSITE, roundMm, roundTo5cm, sharedSpan, sideLength, sideLine, SIDES, sideStart,
  type Side, type Span,
} from "./geometry";
import { addOp, deleteOp, editOp, idGenerator, uniqueName, type ActionResult } from "./ops";
import type { BanThietKe, Cua, EditOp, HCN, Phong } from "./types";

/** Hai hình có chung một đoạn cạnh. */
const touching = (a: HCN, b: HCN) => SIDES.some((c) => sharedSpan(a, c, b) !== null);

/** Chia đôi phòng theo cạnh dài, kèm cửa đi thông hai nửa. Cửa sẵn có theo nửa chứa nó. */
export function splitRoom(design: BanThietKe, p: Phong): ActionResult {
  if (p.loai === "thang" || p.loai === "thang_may") return { error: "Không chia được cầu thang, thang máy." };
  const h = p.hcn;
  const alongX = h.rong >= h.sau;
  const length = alongX ? h.rong : h.sau;
  if (length < 2.4 - EPS) return { error: "Phòng quá nhỏ để chia đôi: mỗi nửa cần rộng ít nhất 1,2 m." };
  const origin = alongX ? h.x : h.y;
  // tường mới không được cắt ngang cửa nào ở hai cạnh nó chạm vào (kể cả cửa khai ở phòng bên)
  const blocked: Span[] = [];
  for (const c of (alongX ? ["truoc", "sau"] : ["trai", "phai"]) as Side[])
    for (const x of design.cua ?? []) {
      const d = spanOnLine(design, x, p.tang, alongX, sideLine(h, c));
      if (d) blocked.push([d[0] - origin - 0.15, d[1] - origin + 0.15]);
    }
  const isBlocked = (v: number) => blocked.some(([a, b]) => a < v - EPS && v + EPS < b);
  let cut = roundTo5cm(length / 2);
  for (let k = 1; isBlocked(cut) && k * 0.05 <= length * 0.25; k++) {
    const options = [roundTo5cm(length / 2 - k * 0.05), roundTo5cm(length / 2 + k * 0.05)];
    cut = options.find((v) => v >= 1.2 && length - v >= 1.2 && !isBlocked(v)) ?? cut;
  }
  if (isBlocked(cut)) return { error: "Chỗ nào chia cũng cắt ngang một cửa. Dời hoặc bỏ bớt cửa rồi chia lại." };

  const A: HCN = alongX ? { ...h, rong: cut } : { ...h, sau: cut };
  const B: HCN = alongX
    ? { ...h, x: roundMm(h.x + cut), rong: roundMm(h.rong - cut) }
    : { ...h, y: roundMm(h.y + cut), sau: roundMm(h.sau - cut) };
  const newId = idGenerator(design);
  const { dt_yeu_cau_m2: _, ...template } = p as Phong & { dt_yeu_cau_m2?: number }; // diện tích yêu cầu ở lại phòng cũ
  const added: Phong = {
    ...template,
    id: newId(p.id),
    ten: uniqueName(p.ten, design.phong.map((q) => q.ten)),
    hcn: B,
    mo_thong: [],
  };
  const ops: EditOp[] = [];

  // phòng đang mở thông với phòng này: nối tiếp với nửa còn giáp nó
  let oldLinks = [...(p.mo_thong ?? [])];
  const linked = design.phong.filter((q) => oldLinks.includes(q.id) || (q.mo_thong ?? []).includes(p.id));
  for (const q of linked) {
    if (!touching(q.hcn, B)) continue;
    const touchesA = touching(q.hcn, A);
    if (!touchesA) oldLinks = oldLinks.filter((x) => x !== q.id);
    added.mo_thong!.push(q.id);
    const links = (q.mo_thong ?? []).filter((x) => touchesA || x !== p.id);
    ops.push(editOp("phong", q.id, { mo_thong: [...links, added.id] }));
  }
  if (p.ho) {
    oldLinks.push(added.id); // hành lang hở: hai nửa vẫn thông nhau, không xây tường ngăn
    added.mo_thong!.push(p.id);
  }
  const roomChanges: Record<string, unknown> = { hcn: A };
  if (oldLinks.length || p.mo_thong) roomChanges.mo_thong = oldLinks;
  ops.unshift(editOp("phong", p.id, roomChanges), addOp("phong", added));

  const farSide: Side = alongX ? "phai" : "sau";
  for (const c of (design.cua ?? []).filter((x) => x.phong === p.id)) {
    const center = doorCenter(c, h);
    if (c.canh === farSide) ops.push(editOp("cua", c.id, { phong: added.id }));
    else if (isHorizontal(c.canh) === alongX) {
      if (center > cut) ops.push(editOp("cua", c.id, { phong: added.id, cach_m: roundMm(center - cut) }));
      else if (c.cach_m == null) ops.push(editOp("cua", c.id, { cach_m: roundMm(center) }));
    }
  }
  if (!p.ho) {
    const newWallLength = alongX ? h.sau : h.rong;
    const standardWidth = doorTemplate(design, "cua_di", p.tang).rong_m;
    const width = Math.min(standardWidth, 1.2, roundTo5cm(newWallLength - 2 * DOOR_GAP));
    const center = roundMm(newWallLength / 2);
    if (width >= 0.7)
      ops.push(addOp("cua", newDoor(design, "cua_di", added, OPPOSITE[farSide], center, width, newId, p.id)));
  }
  return { ops, select: added.id };
}

/** Các phòng cùng tầng chung trọn một cạnh với phòng này: gộp vào thì vẫn là hình chữ nhật. Không nới buồng thang. */
export function mergeableRooms(design: BanThietKe, p: Phong): Phong[] {
  const shafts = ["thang", "thang_may"];
  const sameStorey = design.phong.filter((q) => q.tang === p.tang && q.id !== p.id);
  return sameStorey.filter((q) => !shafts.includes(q.loai) && sharedSide(p.hcn, q.hcn) !== null);
}

/** Cạnh của a mà b áp trọn vào (hai cạnh dài bằng nhau). */
function sharedSide(a: HCN, b: HCN): Side | null {
  const wholeSide = (c: Side) => {
    const d = sharedSpan(a, c, b);
    const length = sideLength(a, c);
    return d !== null && Math.abs(length - sideLength(b, c)) < 1e-3 && Math.abs(d[1] - d[0] - length) < 1e-3;
  };
  return SIDES.find(wholeSide) ?? null;
}

/** Bỏ phòng p, phòng q nới ra nhận chỗ của nó. Cửa ở tường giữa hai phòng bỏ đi; cửa khác của p chuyển sang q. */
export function mergeRooms(design: BanThietKe, p: Phong, q: Phong): ActionResult {
  const c = sharedSide(p.hcn, q.hcn);
  if (!c) return { error: `${p.ten} và ${q.ten} không chung trọn một cạnh nên không gộp được.` };
  const x = Math.min(p.hcn.x, q.hcn.x);
  const y = Math.min(p.hcn.y, q.hcn.y);
  const h: HCN = {
    x,
    y,
    rong: roundMm(Math.max(p.hcn.x + p.hcn.rong, q.hcn.x + q.hcn.rong) - x),
    sau: roundMm(Math.max(p.hcn.y + p.hcn.sau, q.hcn.y + q.hcn.sau) - y),
  };
  const ops: EditOp[] = [];
  // phòng sau khi gộp mở thông với mọi phòng p hoặc q đang mở thông: tường giữa chúng mất, cửa trên đó bỏ theo
  const openTo = (a: Phong, r: Phong) => (a.mo_thong ?? []).includes(r.id) || (r.mo_thong ?? []).includes(a.id);
  const openToP = design.phong.filter((r) => r.id !== q.id && r.id !== p.id && openTo(p, r));
  const openToQ = design.phong.filter((r) => r.id !== p.id && openTo(q, r));
  const wallRemoved = (d: Cua): boolean =>
    [...openToP, ...openToQ].some((r) => {
      const owner = [p, q, r].find((x) => x.id === d.phong);
      if (!owner) return false;
      return (owner === r ? [p, q] : [r]).some((other) => {
        const g = sharedSpan(owner.hcn, d.canh as Side, other.hcn);
        const t = sideStart(owner.hcn, d.canh) + doorCenter(d, owner.hcn);
        return g !== null && g[0] <= t && t <= g[1];
      });
    });
  for (const d of (design.cua ?? []).filter((k) => k.phong !== p.id && k.phong !== q.id && wallRemoved(k)))
    ops.push(deleteOp("cua", d.id));
  for (const d of (design.cua ?? []).filter((k) => k.phong === p.id || k.phong === q.id)) {
    const owner = d.phong === p.id ? p : q;
    if (d.canh === (owner === p ? c : OPPOSITE[c]) || wallRemoved(d)) {
      ops.push(deleteOp("cua", d.id));
      continue;
    }
    const changes: Record<string, unknown> = owner === p ? { phong: q.id } : {};
    if (isHorizontal(d.canh) !== isHorizontal(c)) {
      const center = roundMm(sideStart(owner.hcn, d.canh) + doorCenter(d, owner.hcn) - sideStart(h, d.canh));
      if (center !== d.cach_m) changes.cach_m = center;
    }
    if (Object.keys(changes).length) ops.push(editOp("cua", d.id, changes));
  }
  const links = [...new Set([...(q.mo_thong ?? []), ...openToP.map((r) => r.id)])].filter((r) => r !== p.id);
  for (const r of openToP) {
    const renamed = (r.mo_thong ?? []).map((v) => (v === p.id ? q.id : v));
    ops.push(editOp("phong", r.id, { mo_thong: [...new Set([...renamed, q.id])] }));
  }
  ops.push(
    editOp("phong", q.id, links.length || q.mo_thong ? { hcn: h, mo_thong: links } : { hcn: h }),
    deleteOp("phong", p.id),
  );
  return { ops, select: q.id };
}

/** Thao tác bỏ các phòng: cửa của chúng, mối mở thông tới chúng, rồi chính chúng. */
export function deleteRoomsOps(design: BanThietKe, removed: Phong[]): EditOp[] {
  const ids = new Set(removed.map((p) => p.id));
  return [
    ...(design.cua ?? []).filter((c) => ids.has(c.phong)).map((c) => deleteOp("cua", c.id)),
    ...design.phong
      .filter((q) => !ids.has(q.id) && (q.mo_thong ?? []).some((x) => ids.has(x)))
      .map((q) => editOp("phong", q.id, { mo_thong: q.mo_thong!.filter((x) => !ids.has(x)) })),
    ...removed.map((p) => deleteOp("phong", p.id)),
  ];
}

export function deleteRoom(design: BanThietKe, p: Phong): ActionResult {
  if (design.phong.length === 1) return { error: "Nhà phải còn ít nhất một phòng." };
  return { ops: deleteRoomsOps(design, [p]), select: p.tang };
}
