// Chỗ sàn chưa thuộc phòng nào: sau khi xoá phòng, thêm khối nhà hay thêm tầng hầm. Chia thành các hình chữ nhật lớn nhất
// có thể, mỗi hình đủ cho một phòng.
import { blockOnStorey, EPS, roundMm, storeyIndex } from "./geometry";
import type { BanThietKe, HCN } from "./types";

const MIN_SIZE = 0.3; // m: khe hẹp hơn là sai số vẽ, không phải chỗ trống

/** Các toạ độ khác nhau, xếp tăng dần. */
function gridLines(values: number[]): number[] {
  const sorted = [...values].sort((a, b) => a - b);
  return sorted.filter((v, i) => i === 0 || v - sorted[i - 1] > EPS);
}

/** Hình chữ nhật lớn nhất gồm toàn ô trống của lưới. */
function largestFree(free: boolean[][], xs: number[], ys: number[]): { hcn: HCN; area: number } | null {
  let best: { hcn: HCN; area: number } | null = null;
  for (let x0 = 0; x0 < xs.length - 1; x0++)
    for (let y0 = 0; y0 < ys.length - 1; y0++) {
      let yEnd = ys.length - 1;
      for (let x1 = x0; x1 < xs.length - 1 && free[x1][y0]; x1++) {
        let y = y0;
        while (y < yEnd && free[x1][y]) y++;
        yEnd = y;
        const [rong, sau] = [roundMm(xs[x1 + 1] - xs[x0]), roundMm(ys[yEnd] - ys[y0])];
        if (!best || rong * sau > best.area + EPS)
          best = { hcn: { x: xs[x0], y: ys[y0], rong, sau }, area: rong * sau };
      }
    }
  return best;
}

/** Chỗ trống của tầng `tang`, hình lớn trước. Lòng khối thông tầng ở các tầng trên không có sàn nên không tính. */
export function emptyFloor(design: BanThietKe, tang: string): HCN[] {
  const i = storeyIndex(design, tang);
  const floors = design.khoi.filter((k) => (k.thong_tang ? k.tu_tang === tang : blockOnStorey(k, i, design)));
  const taken = design.phong.filter((p) => p.tang === tang);
  const rects = [...floors, ...taken].map((x) => x.hcn);
  const xs = gridLines(rects.flatMap((h) => [h.x, h.x + h.rong]));
  const ys = gridLines(rects.flatMap((h) => [h.y, h.y + h.sau]));
  const covers = (items: { hcn: HCN }[], x: number, y: number) =>
    items.some(({ hcn: h }) => h.x < x && x < h.x + h.rong && h.y < y && y < h.y + h.sau);
  const free = xs.slice(1).map((x1, a) =>
    ys.slice(1).map((y1, b) => {
      const [x, y] = [(xs[a] + x1) / 2, (ys[b] + y1) / 2];
      return covers(floors, x, y) && !covers(taken, x, y);
    }),
  );
  const out: HCN[] = [];
  for (let found = largestFree(free, xs, ys); found; found = largestFree(free, xs, ys)) {
    const { hcn: h } = found;
    if (Math.min(h.rong, h.sau) > MIN_SIZE) out.push(h);
    for (let a = 0; a < xs.length - 1; a++)
      for (let b = 0; b < ys.length - 1; b++)
        if (covers([{ hcn: h }], (xs[a] + xs[a + 1]) / 2, (ys[b] + ys[b + 1]) / 2)) free[a][b] = false;
  }
  return out;
}
