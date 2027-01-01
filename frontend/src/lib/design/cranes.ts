// Cầu trục của nhà xưởng: chọn nhịp còn trống và cao độ ray.
import { columnLines } from "./columnLines";
import { axisRange, blockStoreys, EPS, overlapLength, overlaps, type Axis } from "./geometry";
import { addOp, idGenerator, offer, type ActionResult, type Choice, type Choices } from "./ops";
import type { BanThietKe, CauTruc, Khoi } from "./types";
import { formatNumber } from "../format";

const HEADROOM = 1.5; // m: từ ray tới đỉnh cột, như CRANE_HEADROOM của máy chủ
const MIN_RAIL = 3; // m trên sàn xưởng
const USUAL_RAIL = 7;
const CLEARANCE = 1; // m: văn phòng trong nhịp phải thấp hơn ray chừng này thì cầu trục mới chạy qua

/** Khối lắp được cầu trục: lòng xưởng khung thép, một không gian từ nền tới mái. */
export const isHall = (design: BanThietKe, k: Khoi) =>
  design.phong_cach?.goi === "cong_nghiep" && (!!k.thong_tang || k.tu_tang === k.den_tang);

/** Cao độ sàn tầng thứ i so với sàn tầng 1. */
const levelOf = (design: BanThietKe, i: number) => {
  const sum = (items: BanThietKe["tang"]) => items.reduce((total, t) => total + t.cao_m, 0);
  return sum(design.tang.slice(0, i)) - sum(design.tang.filter((t) => t.ham));
};

/** Số thứ tự các nhịp chưa có cầu trục và không có văn phòng, sàn lửng nào cao tới gần ray. */
function freeBays(design: BanThietKe, k: Khoi, rail: number): number[] {
  const axis: Axis = k.hcn.rong <= k.hcn.sau ? "x" : "y"; // nhịp đếm theo cạnh ngắn
  const lines = columnLines(design, k, axis);
  const inside = design.khoi.filter((o) => {
    const top = levelOf(design, blockStoreys(design, o)[1] + 1);
    return o.id !== k.id && !o.thong_tang && overlaps(o.hcn, k.hcn) && top > rail - CLEARANCE + EPS;
  });
  return lines.slice(1).flatMap((end, n) => {
    const taken = (design.cau_truc ?? []).some((c) => c.khoi === k.id && (c.nhip ?? 1) === n + 1);
    const blocked = inside.some((o) => overlapLength(axisRange(o.hcn, axis), [lines[n], end]) > EPS);
    return taken || blocked ? [] : [n + 1];
  });
}

export function addCrane(design: BanThietKe, k: Khoi): ActionResult | Choices {
  const [from, to] = blockStoreys(design, k);
  const [floor, eaves] = [levelOf(design, from), levelOf(design, to + 1)];
  const highest = Math.floor((eaves - HEADROOM) * 10 + EPS) / 10;
  if (highest < floor + MIN_RAIL - EPS)
    return {
      error: `Khối này cao ${formatNumber(eaves - floor, 2)} m tới đỉnh cột. Cần ít nhất ` +
        `${formatNumber(MIN_RAIL + HEADROOM, 1)} m mới đủ chỗ cho cầu trục.`,
    };
  const sample = (design.cau_truc ?? [])[0];
  const cao_ray_m = Math.min(sample?.cao_ray_m ?? USUAL_RAIL, highest);
  const choices: Choice[] = freeBays(design, k, cao_ray_m).map((nhip) => ({
    label: `Nhịp ${nhip}`,
    run: () => {
      const crane: CauTruc = {
        id: idGenerator(design)(sample?.id ?? "CT0"),
        khoi: k.id,
        nhip,
        tai_trong_t: sample?.tai_trong_t ?? 5,
        cao_ray_m,
      };
      return { ops: [addOp("cau_truc", crane)], select: crane.id };
    },
  }));
  const side = k.hcn.rong <= k.hcn.sau ? "bên trái sang" : "phía đường vào";
  return offer(`Cầu trục chạy dọc nhịp nào? Nhịp đếm từ ${side}.`, choices, {
    error: "Nhịp nào của khối này cũng đã có cầu trục, hoặc có văn phòng đứng trong nhịp.",
  });
}
