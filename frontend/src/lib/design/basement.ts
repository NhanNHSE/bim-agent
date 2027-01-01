// Tầng hầm để xe dưới các khối nhà, và dốc xe từ sân xuống hầm.
import { standsAlone } from "./blockGroups";
import { columnLines } from "./columnLines";
import { spanOnLine } from "./doors";
import { emptyFloor } from "./emptyFloor";
import { touches } from "./followers";
import {
  blockOnStorey, crossRange, EPS, isHorizontal, isInside, OPPOSITE, overlapLength, overlaps, roundMm, sharedSpan,
  sideLength, sideLine, SIDES, sideStart, storeyIndex, subtract, type Axis, type Side, type Span,
} from "./geometry";
import { groundStoreyId } from "./items";
import { connectRoom, placeRoom } from "./newRooms";
import { addOp, EditBatch, editOp, idGenerator, offer, type ActionResult, type Choice, type Choices } from "./ops";
import { occupied } from "./site";
import type { BanThietKe, HCN, Khoi, Phong, Tang } from "./types";
import { formatNumber } from "../format";

const BASEMENT_HEIGHT = 3; // m: dưới dầm còn khoảng 2,4 m; hầm cao hơn thì dốc xe dài thêm
const DOOR_HEIGHT = 2.2; // m: vừa dưới dầm của tầng cao 3 m
const MAX_SLOPE = 0.15; // như RAMP_MAX_SLOPE của máy chủ
const RAMP_WIDTHS = [4, 3.5, 3]; // m, kể cả hai tường chắn
const DOOR_CLEARANCE = 0.5; // m: dốc không chắn lối ra của cửa tầng 1

const SHAFTS = ["thang", "thang_may"];

// ───────────────────────── tầng hầm ─────────────────────────

/** Thêm tầng hầm để xe dưới mọi khối của tầng 1, trừ nhà phụ đứng rời. Cầu thang, thang máy kéo thẳng xuống; chỗ còn lại là chỗ để xe. */
export function addBasement(design: BanThietKe): ActionResult {
  const ground = groundStoreyId(design)!;
  const groundIndex = storeyIndex(design, ground);
  const shafts = design.phong.filter((p) => p.tang === ground && SHAFTS.includes(p.loai));
  if (!shafts.some((p) => p.loai === "thang"))
    return { error: "Tầng 1 chưa có cầu thang nên không có lối xuống hầm. Đổi loại một phòng thành cầu thang rồi thử lại." };
  const batch = new EditBatch(design);
  const basement: Tang = { id: batch.newId("H0"), ten: "Tầng hầm", cao_m: BASEMENT_HEIGHT, ham: true };
  batch.push({ lam: "thay", muc: "tang", gia_tri: [basement, ...design.tang] });
  for (const k of design.khoi.filter((x) => blockOnStorey(x, groundIndex, design) && !standsAlone(x)))
    batch.add("khoi", { ...k, id: batch.newId("KH0"), tu_tang: basement.id, den_tang: basement.id } satisfies Khoi);
  const copies = shafts.map((p) => {
    const id = batch.newId(p.id);
    batch.add("phong", { id, ten: p.ten, tang: basement.id, loai: p.loai, hcn: p.hcn } satisfies Phong);
    return { upstairs: p, id };
  });
  const parking = emptyFloor(batch.design, basement.id).map((h) =>
    placeRoom(batch, basement.id, h, "Chỗ để xe", "de_xe"));
  openTogether(batch, parking);
  for (const { upstairs, id } of copies) openShaft(batch, design, upstairs, id);
  for (const { id } of copies) connectRoom(batch, id);
  return { ops: batch.ops, select: basement.id, movable: (batch.design.cua ?? []).map((c) => c.id) };
}

/** Các phần của chỗ để xe giáp nhau thì mở thông, không xây tường ngăn. */
function openTogether(batch: EditBatch, ids: string[]) {
  const rooms = batch.design.phong.filter((p) => ids.includes(p.id));
  for (const p of rooms) {
    const mo_thong = rooms.filter((q) => q.id !== p.id && touches(p.hcn, q.hcn)).map((q) => q.id);
    if (mo_thong.length) batch.push(editOp("phong", p.id, { mo_thong }));
  }
}

/** Đầu buồng thang có chân thang: đầu mở thông, như `stair_foot.py` của máy chủ. */
function footSide(design: BanThietKe, stairwell: Phong): Side {
  const [near, far]: Side[] = stairwell.hcn.rong >= stairwell.hcn.sau ? ["trai", "phai"] : ["truoc", "sau"];
  const joined = design.phong.filter((q) => q.mo_thong?.includes(stairwell.id) || stairwell.mo_thong?.includes(q.id));
  const isOpen = (side: Side) => joined.some((q) => sharedSpan(stairwell.hcn, side, q.hcn));
  return isOpen(far) && !isOpen(near) ? far : near;
}

/** Lối vào buồng thang ở hầm giống tầng 1: chỗ tầng 1 mở thông thì hầm mở thông, chỗ tầng 1 có cửa thì hầm có cửa. */
function openShaft(batch: EditBatch, design: BanThietKe, upstairs: Phong, id: string) {
  const parking = batch.design.phong.filter((p) => p.loai === "de_xe" && touches(p.hcn, upstairs.hcn));
  const isOpen = design.phong.some((q) => q.mo_thong?.includes(upstairs.id) || upstairs.mo_thong?.includes(q.id));
  if (isOpen) {
    const foot = footSide(design, upstairs);
    const beside = parking.filter((p) => sharedSpan(upstairs.hcn, foot, p.hcn));
    if (beside.length) return batch.push(editOp("phong", id, { mo_thong: beside.map((p) => p.id) }));
  }
  for (const side of SIDES)
    for (const c of design.cua ?? []) {
      if (c.loai !== "cua_di") continue;
      const span = spanOnLine(design, c, upstairs.tang, isHorizontal(side), sideLine(upstairs.hcn, side));
      const onSide = (h: HCN) => {
        const wall = sharedSpan(upstairs.hcn, side, h);
        return span !== null && wall !== null && overlapLength(wall, span) > c.rong_m - EPS;
      };
      if (!parking.some((p) => onSide(p.hcn))) continue;
      const cach_m = roundMm((span![0] + span![1]) / 2 - sideStart(upstairs.hcn, side));
      const cao_m = Math.min(c.cao_m, DOOR_HEIGHT);
      batch.add("cua", { ...c, id: batch.newId(c.id), phong: id, canh: side, cach_m, cao_m });
    }
}

// ───────────────────────── dốc xe ─────────────────────────

/** Từ mặt sân xuống sàn tầng hầm bao nhiêu mét. */
function dropTo(design: BanThietKe, tang: string): number {
  const below = design.tang.slice(storeyIndex(design, tang)).filter((t) => t.ham);
  return below.reduce((sum, t) => sum + t.cao_m, 0) + (design.khu_dat.cot_san_m ?? -0.45);
}

const SIDE_LABEL: Record<Side, string> = { truoc: "Phía trước", sau: "Phía sau", trai: "Bên trái", phai: "Bên phải" };

/** Chỗ đặt dốc ở phía `side` của nhà: cả bề rộng dốc nằm giữa hai cột, không chắn cửa tầng 1, không đè lên gì. */
function rampSpot(design: BanThietKe, tang: string, side: Side, length: number): HCN | null {
  const ground = groundStoreyId(design)!;
  const [low, high] = [storeyIndex(design, tang), storeyIndex(design, ground)];
  const along: Axis = isHorizontal(side) ? "x" : "y"; // trục dọc theo tường hầm
  const inTheWay = occupied(design, low, high);
  const lot: HCN = { x: 0, y: 0, rong: design.khu_dat.rong_m, sau: design.khu_dat.dai_m };
  const spots: { hcn: HCN; score: number }[] = [];
  for (const k of design.khoi.filter((x) => blockOnStorey(x, low, design))) {
    const line = sideLine(k.hcn, side);
    const rect = (a: number, width: number): HCN => {
      const start = roundMm(side === "truoc" || side === "trai" ? line - length : line);
      return along === "x" ? { x: a, y: start, rong: width, sau: length } : { x: start, y: a, rong: length, sau: width };
    };
    const wall: Span = [sideStart(k.hcn, side), roundMm(sideStart(k.hcn, side) + sideLength(k.hcn, side))];
    const keepOut: Span[] = [
      ...inTheWay.filter((h) => overlaps(h, rect(wall[0], wall[1] - wall[0]))).map((h) => crossRange(h, along === "x" ? "y" : "x")),
      ...design.phong.filter((p) => p.tang === tang && SHAFTS.includes(p.loai) && Math.abs(sideLine(p.hcn, side) - line) < EPS)
        .map((p): Span => [sideStart(p.hcn, side), sideStart(p.hcn, side) + sideLength(p.hcn, side)]),
      ...(design.cua ?? []).filter((c) => c.loai === "cua_di").flatMap((c) => {
        const d = spanOnLine(design, c, ground, isHorizontal(side), line);
        return d ? [[d[0] - DOOR_CLEARANCE, d[1] + DOOR_CLEARANCE] as Span] : [];
      }),
    ];
    const free = keepOut.reduce<Span[]>(subtract, [wall]);
    const columns = columnLines(design, k, along);
    const openings = columns.slice(1).flatMap((end, n) => // phần còn trống của từng gian giữa hai cột
      free.map(([p, q]): Span => [Math.max(p, columns[n]), Math.min(q, end)]));
    for (const [p, q] of openings)
      for (const width of RAMP_WIDTHS) {
        const hcn = rect(roundMm((p + q - width) / 2), width);
        if (width > q - p + EPS || !isInside(hcn, lot)) continue;
        const offCentre = Math.abs(p + q - wall[0] - wall[1]) / 2;
        spots.push({ hcn, score: width * 10 - offCentre / 10 });
      }
  }
  return spots.sort((p, q) => q.score - p.score)[0]?.hcn ?? null;
}

/** Thêm dốc xe thẳng từ sân xuống tầng hầm `tang`, dốc không quá 15 %. */
export function addRamp(design: BanThietKe, tang: string): ActionResult | Choices {
  const drop = dropTo(design, tang);
  const length = roundMm(Math.ceil((drop / MAX_SLOPE) * 20 - 1e-6) / 20);
  const choices: Choice[] = SIDES.flatMap((side) => {
    const hcn = rampSpot(design, tang, side, length);
    if (!hcn) return [];
    const id = idGenerator(design)((design.doc_xe ?? [])[0]?.id ?? "DX0");
    const ramp = { id, hcn, huong_xuong: OPPOSITE[side], tang };
    const width = isHorizontal(side) ? hcn.rong : hcn.sau;
    return [{
      label: `${SIDE_LABEL[side]} (dài ${formatNumber(length, 1)} m, rộng ${formatNumber(width, 1)} m)`,
      run: () => ({ ops: [addOp("doc_xe", ramp)], select: id }),
    }];
  });
  return offer("Đặt dốc xe ở phía nào?", choices, { error: whyNoRamp(design, tang, length, drop) });
}

/** Phía nào của nhà cũng không đặt được dốc: vì đất nông hay vì vướng cửa, bậc, khối khác. */
function whyNoRamp(design: BanThietKe, tang: string, length: number, drop: number): string {
  const blocks = design.khoi.filter((k) => blockOnStorey(k, storeyIndex(design, tang), design)).map((k) => k.hcn);
  const { rong_m, dai_m } = design.khu_dat;
  const open = Math.max(
    Math.min(...blocks.map((h) => h.x)), Math.min(...blocks.map((h) => h.y)),
    rong_m - Math.max(...blocks.map((h) => h.x + h.rong)), dai_m - Math.max(...blocks.map((h) => h.y + h.sau)),
  );
  const need = `Dốc xuống sâu ${formatNumber(drop, 2)} m phải dài ${formatNumber(length, 1)} m để không dốc quá 15 %`;
  return open < length - EPS
    ? `${need}, mà quanh nhà chỗ rộng nhất chỉ có ${formatNumber(open, 1)} m. Nới khu đất, hoặc giảm chiều cao tầng hầm.`
    : `${need}. Đất đủ dài nhưng chỗ nào cũng vướng cửa ra vào, bậc, cột hay khối nhà khác.`;
}
