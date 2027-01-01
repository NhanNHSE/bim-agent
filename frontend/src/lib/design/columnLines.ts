// Các hàng cột khung trong từng khối nhà. Chia đúng như máy chủ (`bay_lines` trong backend/building/frame.py), để chỗ đặt khối
// mới, dốc xe, cửa sổ tính ở đây không trúng cột khi dựng. Sửa cách chia ở một bên thì sửa cả bên kia.
import { houseOf } from "./blockGroups";
import { axisRange, EPS, roundMm, type Axis } from "./geometry";
import type { BanThietKe, Khoi } from "./types";

const WALL_BAY = 4.5; // m: khối không khai nhịp thì cột dọc cạnh dài cách nhau không quá chừng này
const MIN_BAY = 1.5; // m: hàng cột mượn của khối khác mà tạo nhịp ngắn hơn mức này thì bỏ

const area = (k: Khoi) => k.hcn.rong * k.hcn.sau;
const longAxis = (k: Khoi): Axis => (k.hcn.sau >= k.hcn.rong - EPS ? "y" : "x");
const isGrid = (k: Khoi) => Boolean(k.luoi_cot_m || k.nhip_x_m?.length || k.nhip_y_m?.length);

/** Chia đều đoạn a–b thành các nhịp không quá `widest`; trả các đường chia, không kể đầu a. */
function split(a: number, b: number, widest: number): number[] {
  const n = Math.max(1, Math.ceil((b - a) / widest - 1e-6));
  return Array.from({ length: n }, (_, j) => roundMm(a + ((b - a) * (j + 1)) / n));
}

/** Hàng cột của khối khai lưới cột hoặc khai từng nhịp. */
function gridLines(block: Khoi, axis: Axis): number[] {
  const [lo, hi] = axisRange(block.hcn, axis);
  if (block.luoi_cot_m) return [lo, ...split(lo, hi, block.luoi_cot_m)];
  const lines = [lo];
  for (const bay of (axis === "x" ? block.nhip_x_m : block.nhip_y_m) ?? [hi - lo]) lines.push(roundMm(lines.at(-1)! + bay));
  return lines;
}

/** Toạ độ các hàng cột dọc theo một trục của khối, kể cả hai mép. Khối không khai nhịp chỉ có cột giữa ở cạnh dài: theo mép
 * và hàng cột của các khối lớn hơn trước, rồi chia đều phần còn lại. */
export function columnLines(design: BanThietKe, block: Khoi, axis: Axis): number[] {
  if (isGrid(block)) return gridLines(block, axis);
  if (longAxis(block) !== axis) return [...axisRange(block.hcn, axis)];
  const house = houseOf(design, block, true); // các khối xây liền mượn hàng cột của nhau, nhà đứng riêng thì không
  const shared = new Set(house.flatMap((k) => (isGrid(k) ? gridLines(k, axis) : axisRange(k.hcn, axis))));
  const sameWay = house.filter((k) => !isGrid(k) && longAxis(k) === axis).sort((a, b) => area(b) - area(a));
  for (const k of sameWay) {
    const [lo, hi] = axisRange(k.hcn, axis);
    const fixed = [lo];
    for (const v of [...shared].sort((a, b) => a - b))
      if (v - fixed.at(-1)! >= MIN_BAY - EPS && hi - v >= MIN_BAY - EPS) fixed.push(v);
    fixed.push(hi);
    const lines = [lo, ...fixed.slice(1).flatMap((v, n) => split(fixed[n], v, WALL_BAY))];
    if (k.id === block.id) return lines;
    for (const v of lines) shared.add(v);
  }
  return [...axisRange(block.hcn, axis)];
}
