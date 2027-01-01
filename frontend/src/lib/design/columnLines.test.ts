import { describe, expect, it } from "vitest";
import { columnLines } from "./columnLines";
import { sample } from "./testHouse";
import type { BanThietKe, Khoi } from "./types";

// Số mong đợi chép từ khung do máy chủ chia (backend/building/frame.py, `bay_lines`).
describe("hàng cột khớp máy chủ", () => {
  it("khối nhỏ theo hàng cột của khối lớn bên cạnh", () => {
    const villa = sample("biet-thu");
    const lines = (id: string) => columnLines(villa, villa.khoi.find((k) => k.id === id)!, "y");
    expect(lines("K-giua")).toEqual([5.8, 9.2, 12.6, 16]);
    expect(lines("K-phai")).toEqual([6.6, 9.2, 12.6, 16]);
    expect(columnLines(villa, villa.khoi.find((k) => k.id === "K-phai")!, "x")).toEqual([10.2, 13.4]);
  });
  it("khối khai nhịp hoặc lưới cột thì theo đúng số đã khai, khối vuông chia theo chiều sâu", () => {
    const block = (x: Partial<Khoi>): Khoi =>
      ({ id: "K", hcn: { x: 0, y: 0, rong: 9, sau: 9 }, tu_tang: "T1", den_tang: "T1", ...x });
    const of = (k: Khoi) => (["x", "y"] as const).map((axis) => columnLines({ khoi: [k] } as BanThietKe, k, axis));
    expect(of(block({}))).toEqual([[0, 9], [0, 4.5, 9]]);
    expect(of(block({ luoi_cot_m: 4 }))).toEqual([[0, 3, 6, 9], [0, 3, 6, 9]]);
    expect(of(block({ nhip_x_m: [5, 4] }))).toEqual([[0, 5, 9], [0, 9]]);
  });
});
