// Nhân bản khối nhà, phần 2: chép từng mục sang chỗ mới, rồi sửa chỗ giáp nhà cũ (mở thông, cửa đi, cửa sổ, mái chung).
import { CORNER_WALL, coveredDoors, removeCovered } from "./coveredDoors";
import type { Group } from "./copyPlacement";
import { isExteriorDoor, spanOnLine } from "./doors";
import { touches } from "./followers";
import {
  blockStoreys, EPS, isHorizontal, OPPOSITE, overlapLength, overlaps, roomOfDoor, roundMm, sharedSpan, sideLine,
  sideStart, storeyIndex, type Side,
} from "./geometry";
import { groundStoreyId } from "./items";
import { connectRoom, hasWayIn } from "./newRooms";
import { addOp, deleteOp, EditBatch, editOp, uniqueName, type Edit } from "./ops";
import { placeBays, placeCrane, placeDoor, placeRect, placeSide, placeValue, type Placement } from "./placement";
import { hasRoof } from "./storeys";
import type { BanThietKe, CauTruc, Cua, HCN, Khoi, MatDung } from "./types";

type Ids = Map<string, string>; // mã gốc → mã bản sao

/** Chép cả nhóm khối sang chỗ `at`. `source`: bản để chép ra khi không chép đúng y nhà đang có (xem emptyHall).
 * `keep`: nhóm đã nhấc khỏi `design` và đặt lại chỗ khác (moveBlock.ts), nên giữ nguyên mã, tên và các ô đã khai. */
export function copyGroup(
  design: BanThietKe, g: Group, at: Placement, note = "", source = design, keep = false,
): Edit {
  const batch = new EditBatch(design);
  const idFor = (id: string) => (keep ? id : batch.newId(id));
  const moved = (x: { hcn: HCN }) => ({ hcn: placeRect(x.hcn, at) });
  const copyAll = <T extends { id: string }>(muc: string, items: T[], change: (x: T) => object): Ids =>
    new Map(items.map((x) => {
      const id = idFor(x.id);
      batch.add(muc, { ...x, ...change(x), id });
      return [x.id, id];
    }));

  const ground = storeyIndex(design, groundStoreyId(design)!);
  const khoi = copyAll("khoi", g.khoi, (k) => ({
    ...moved(k), ...placeBays(k, at), tu_tang: design.tang[Math.max(ground, blockStoreys(design, k)[0])].id,
  }));
  const names = design.phong.map((p) => p.ten);
  const phong = copyAll("phong", g.phong, ({ mo_thong: _, dt_yeu_cau_m2: __, ...p }) => {
    if (keep) return { ...moved(p), mo_thong: [] };
    names.push(uniqueName(p.ten, names));
    return { ...moved(p), ten: names.at(-1), mo_thong: [], dt_yeu_cau_m2: undefined };
  });
  copyLinks(batch, source, g, phong);
  const cua = copyAll("cua", g.cua, (c) => ({
    phong: phong.get(c.phong)!, ...placeDoor(c, roomOfDoor(source, c)!.hcn, at),
  }));
  copyAll("ban_cong", g.ban_cong, (b) => ({ ...moved(b), canh_lan_can: b.canh_lan_can?.map((c) => placeSide(c, at)) }));
  copyAll("cot", g.cot, (c) => ({ [at.axis]: placeValue(c[at.axis], at) }));
  copyAll("bac", g.bac, (b) => ({ ...moved(b), huong_xuong: placeSide(b.huong_xuong, at) }));
  copyAll("mai", g.mai, moved);
  const ofBlocks = <T extends { khoi: string }>(items: T[] = []) => items.filter((v) => khoi.has(v.khoi));
  for (const muc of ["vach_kinh", "lam"] as const)
    copyAll<MatDung>(muc, ofBlocks(source[muc]), (v) => ({ khoi: khoi.get(v.khoi)!, canh: placeSide(v.canh, at) }));
  copyAll<CauTruc>("cau_truc", ofBlocks(source.cau_truc), (v) => ({
    khoi: khoi.get(v.khoi)!, nhip: placeCrane(source, v, at),
  }));
  for (const k of g.khoi) addMissingRoof(batch, source, k, khoi.get(k.id)!);

  // chỗ bản sao áp vào nhà cũ: những cửa trước nhìn ra ngoài, của cả hai bên
  const facing = g.khoi.flatMap((k) => {
    const [from, to] = blockStoreys(design, k);
    return coveredDoors(design, moved(k).hcn, Math.max(from, ground), to)
      .filter(({ door, usable }) => !usable || roomsAcross(batch.design, door).some((x) => x.open))
      .map((c) => c.door.id);
  });
  const newRooms = new Set(phong.values());
  const exterior = g.cua.filter((c) => isExteriorDoor(source, c)).map((c) => cua.get(c.id)!);
  const blind = exterior.filter((id) => facesOldHouse(batch.design, id, newRooms));
  const lost = removeCovered(
    batch, [...facing, ...blind], new Set(keep ? [] : blind), keep ? "chỗ giáp mới" : "khối mới",
  );
  const doors = [...cua.values(), ...copyDoorsOfNeighbours(batch, source, phong, at, idFor)];
  removeMisplacedDoors(batch, doors, newRooms);
  if (!keep) // mất cửa vì dời chỗ thì trổ lại; dời khối thì moveBlock.ts lo cả hai bên
    for (const p of g.phong) if (hasWayIn(source, p)) connectRoom(batch, phong.get(p.id)!);

  return {
    ops: batch.ops,
    select: khoi.get(g.khoi[0].id)!,
    movable: (batch.design.cua ?? []).map((c) => c.id),
    note: [note, lost].filter(Boolean).join(" ") || undefined,
  };
}

/** Phòng thông nhau trong nhóm thì bản sao cũng thông nhau. Phòng thông ra nhà cũ thì vẫn thông, nếu còn giáp nhau. */
function copyLinks(batch: EditBatch, source: BanThietKe, g: Group, copies: Ids) {
  const roomOf = (id: string) => batch.design.phong.find((p) => p.id === id)!;
  for (const p of g.phong) {
    const mine = roomOf(copies.get(p.id)!);
    const openTo = (q: string) => copies.get(q) ?? (touches(mine.hcn, roomOf(q).hcn) ? q : undefined);
    const mo_thong = (p.mo_thong ?? []).map(openTo).filter((x) => x !== undefined);
    if (mo_thong.length) batch.push(editOp("phong", mine.id, { mo_thong }));
  }
  for (const q of source.phong.filter((x) => x.mo_thong?.some((o) => copies.has(o)) && !copies.has(x.id))) {
    const more = q.mo_thong!.flatMap((o) => copies.get(o) ?? []).filter((id) => touches(q.hcn, roomOf(id).hcn));
    if (more.length) batch.push(editOp("phong", q.id, { mo_thong: [...(roomOf(q.id).mo_thong ?? []), ...more] }));
  }
}

/** Cửa đi khai ở phòng của nhà cũ mà mở sang phòng được chép: bản sao khai ở phía phòng mới. */
function copyDoorsOfNeighbours(
  batch: EditBatch, design: BanThietKe, copies: Ids, at: Placement, idFor: (id: string) => string,
): string[] {
  const added: string[] = [];
  for (const c of design.cua ?? []) {
    const owner = roomOfDoor(design, c);
    if (!owner || copies.has(owner.id) || c.loai !== "cua_di") continue;
    const target = roomsAcross(design, c).find((x) => x.whole && copies.has(x.id));
    if (!target) continue;
    const span = spanOnLine(design, c, owner.tang, isHorizontal(c.canh), sideLine(owner.hcn, c.canh))!;
    const center = (span[0] + span[1]) / 2;
    const canh = placeSide(OPPOSITE[c.canh as Side], at);
    const mine = batch.design.phong.find((p) => p.id === copies.get(target.id))!;
    const moves = isHorizontal(canh) === (at.axis === "x");
    const id = idFor(c.id);
    const cach_m = roundMm((moves ? placeValue(center, at) : center) - sideStart(mine.hcn, canh));
    batch.add("cua", { ...c, id, phong: mine.id, canh, cach_m });
    added.push(id);
  }
  return added;
}

/** Khối dùng chung mái với khối không được chép thì bản sao cần mái riêng, cùng kiểu. */
function addMissingRoof(batch: EditBatch, design: BanThietKe, k: Khoi, copyId: string) {
  const copy = batch.design.khoi.find((x) => x.id === copyId)!;
  if (!hasRoof(design, k) || hasRoof(batch.design, copy)) return;
  const shared = design.mai!.find((m) => m.tren_tang === k.den_tang && overlaps(m.hcn, k.hcn))!;
  batch.push(addOp("mai", { ...shared, id: batch.newId(shared.id), hcn: { ...copy.hcn } }));
}

/** Các phòng ở phía bên kia một cửa, hoặc cách mép cửa chưa tới `margin` mét. `whole`: cả bề rộng cửa nằm trên đoạn
 * tường chung với phòng đó. `open`: hai phòng mở thông nên giữa chúng không có tường. */
export function roomsAcross(
  design: BanThietKe, c: Cua, margin = 0,
): { id: string; loai: string; whole: boolean; open: boolean }[] {
  const p = roomOfDoor(design, c)!;
  const span = spanOnLine(design, c, p.tang, isHorizontal(c.canh), sideLine(p.hcn, c.canh))!;
  return design.phong.flatMap((q) => {
    const shared = q.tang === p.tang && q.id !== p.id ? sharedSpan(p.hcn, c.canh as Side, q.hcn) : null;
    const common = shared ? overlapLength(shared, span) : -Infinity;
    const open = !!p.mo_thong?.includes(q.id) || !!q.mo_thong?.includes(p.id);
    return common > EPS - margin ? [{ id: q.id, loai: q.loai, whole: common > c.rong_m - EPS, open }] : [];
  });
}

/** Cửa ngoài của bản sao nay áp vào nhà cũ: cửa sổ hết nhìn ra ngoài, cửa đi trúng góc tường nhà cũ. */
function facesOldHouse(design: BanThietKe, id: string, newRooms: Set<string>): boolean {
  const c = design.cua!.find((x) => x.id === id)!;
  const old = roomsAcross(design, c, CORNER_WALL).filter((x) => !newRooms.has(x.id));
  return old.some((x) => c.loai === "cua_so" || !x.whole);
}

/** Cửa đi chép sang chỗ mới mà trúng chỗ giao tường, mở thẳng vào thang của nhà cũ, hay đè lên cửa có sẵn thì bỏ. */
function removeMisplacedDoors(batch: EditBatch, ids: string[], newRooms: Set<string>) {
  for (const id of ids) {
    const { design } = batch;
    const c = design.cua!.find((x) => x.id === id);
    if (c?.loai !== "cua_di") continue;
    const p = roomOfDoor(design, c)!;
    const place = (x: Cua) => spanOnLine(design, x, p.tang, isHorizontal(c.canh), sideLine(p.hcn, c.canh));
    const clash = design.cua!.some((x) => {
      const other = x.id === id ? null : place(x);
      return other !== null && overlapLength(other, place(c)!) > -0.1;
    });
    const blocked = roomsAcross(design, c).some((x) => !x.whole || (x.loai === "thang" && !newRooms.has(x.id)));
    if (clash || blocked) batch.push(deleteOp("cua", id));
  }
}
