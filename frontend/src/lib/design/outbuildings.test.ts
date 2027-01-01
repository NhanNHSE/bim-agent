import { describe, expect, it } from "vitest";
import { itemActions } from "./actions";
import { addBasement } from "./basement";
import { columnLines } from "./columnLines";
import { driveways } from "./driveways";
import { grow, isInside, overlaps } from "./geometry";
import { wholeHouse } from "./moveUnit";
import { previewDesign, type ActionResult, type Choices, type Edit } from "./ops";
import { addGuardhouse, addParking } from "./outbuildings";
import { vehicleSides } from "./outbuildingSpots";
import { copyStorey } from "./storeys";
import { NHA, sample, SAMPLES } from "./testHouse";
import type { BanThietKe, HCN } from "./types";
import { keepClear } from "./yard";

const ways = (r: ActionResult | Choices): [string, Edit][] => {
  const all: [string, ActionResult][] = "choices" in r ? r.choices.map((c) => [c.label, c.run()]) : [["", r]];
  return all.flatMap(([label, x]) => ("ops" in x ? [[label, x]] : []));
};
const added = (design: BanThietKe, x: Edit) => {
  const d = previewDesign(design, x.ops);
  return { d, block: d.khoi.find((k) => k.id === x.select)! };
};
const both = (design: BanThietKe) => [...ways(addGuardhouse(design)), ...ways(addParking(design))];
const VILLA = sample("biet-thu");

describe("nhà bảo vệ, nhà xe", () => {
  it("hỏi góc đất, kèm cỡ và số xe", () => {
    expect(ways(addGuardhouse(VILLA)).map(([label]) => label)).toEqual([
      "Phía trước, bên trái (3,6 × 3 m)", "Phía trước, bên phải (3,6 × 3 m)",
    ]);
    expect(ways(addParking(VILLA)).map(([label]) => label)).toEqual([
      "Phía trước, bên trái (1 ô tô, 3 × 5 m)", "Phía trước, bên phải (xe máy, 4 × 2,5 m)",
      "Phía sau, bên trái (xe máy, 4 × 2,5 m)", "Phía sau, bên phải (xe máy, 4 × 2,5 m)",
    ]);
  });
  it("nhà bảo vệ có phòng, cửa đi phía sau, cửa sổ nhìn đường và nhìn lối vào, mái; nền cao hơn sân 15 cm", () => {
    const { d, block } = added(VILLA, ways(addGuardhouse(VILLA))[1][1]);
    expect(block).toMatchObject({ tu_tang: "T1", den_tang: "T1", cao_m: 3, nen_m: -0.3 });
    const room = d.phong.find((p) => p.ten === "Phòng bảo vệ")!;
    expect(room.hcn).toEqual(block.hcn);
    expect(d.cua!.filter((c) => c.phong === room.id).map((c) => [c.loai, c.canh])).toEqual([
      ["cua_di", "sau"], ["cua_so", "truoc"], ["cua_so", "trai"],
    ]);
    expect(d.mai!.at(-1)).toMatchObject({ hcn: block.hcn, tren_tang: "T1", kieu: "chop" });
  });
  it("nhà xe để hở, nền gần bằng mặt sân, cột cách nhau 5 m để đậu được hai xe mỗi gian", () => {
    const school = sample("truong-hoc");
    const { d, block } = added(school, ways(addParking(school))[0][1]);
    expect(d.phong.at(-1)).toMatchObject({ ten: "Nhà để xe", loai: "de_xe", ho: "khong" });
    expect(block).toMatchObject({ cao_m: 2.8, nen_m: -0.4 });
    expect(columnLines(d, block, block.hcn.rong > block.hcn.sau ? "x" : "y")).toHaveLength(4);
  });
  it.each(SAMPLES)("%s: chỗ nào cũng nằm trong đất, cách nhà, không chắn lối ra, xe vào được", (name) => {
    const design = sample(name);
    const lot: HCN = { x: 0, y: 0, rong: design.khu_dat.rong_m, sau: design.khu_dat.dai_m };
    expect(both(design).length).toBeGreaterThan(name === "van-phong" ? 1 : 2); // văn phòng: sân sau hẹp, chỉ còn nhà bảo vệ
    for (const [label, x] of both(design)) {
      const { block: { hcn } } = added(design, x);
      expect(isInside(grow(hcn, 0.3), lot), label).toBe(true);
      expect(design.khoi.some((k) => overlaps(grow(hcn, 0.99), k.hcn)), label).toBe(false);
      expect(keepClear(design).some((h) => overlaps(h, hcn)), label).toBe(false);
      if (x.select.startsWith("NXE")) {
        const entry = design.loai_cong_trinh ? "wide" : "deep";
        expect(vehicleSides(design, hcn, { lane: 1.2, apron: 1.2, entry }).length, label).toBeGreaterThan(0);
      }
    }
  });
  it("đất kín thì nói cần bao nhiêu chỗ", () => {
    const tight = { ...NHA, khu_dat: { rong_m: 12, dai_m: 11 } };
    expect(addGuardhouse(tight)).toEqual({
      error: "Sân trước không còn chỗ cho nhà bảo vệ: cần khoảng trống 3 × 2,4 m, cách nhà 1 m, không chắn lối ra đường.",
    });
    expect(addParking(tight)).toEqual({
      error: "Trên sân không còn chỗ cho nhà xe: cần khoảng trống 4 × 2,5 m, cách nhà 1 m, và lối xe rộng 1,2 m từ đường vào.",
    });
  });
  it("sân sau rộng mà không có lối xe vào thì không đặt nhà xe ở đó", () => {
    // nhà rộng kín ngang đất: xe chỉ tới được sân trước
    const wall: BanThietKe = { ...NHA, khu_dat: { rong_m: 12, dai_m: 30 }, bac: [] };
    expect(ways(addParking(wall))).toHaveLength(0);
    expect(ways(addParking({ ...wall, khu_dat: { rong_m: 16, dai_m: 30 } })).map(([l]) => l.slice(0, 8))).toContain("Phía sau");
  });
  it("nhà bảo vệ nhìn thẳng ra đường, không đứng khuất sau nhà xe", () => {
    const school = sample("truong-hoc");
    const { d, block: shed } = added(school, ways(addParking(school))[0][1]);
    const spots = ways(addGuardhouse(d)).map(([, x]) => added(d, x).block.hcn);
    expect(spots).toHaveLength(2);
    for (const h of spots) expect(h.x >= shed.hcn.x + shed.hcn.rong || h.y < shed.hcn.y).toBe(true);
  });
  it("nhà bảo vệ đặt sau không bịt lối vào nhà xe đã có", () => {
    for (const [, x] of ways(addParking(VILLA))) {
      const { d, block } = added(VILLA, x);
      for (const [label, y] of ways(addGuardhouse(d))) {
        const after = added(d, y).d;
        expect(driveways(after, 1.2)(grow(block.hcn, 1.2)), label).toBe(true);
      }
    }
  });
});

describe("nhà phụ không kéo theo nhà chính", () => {
  const { d, block } = added(VILLA, ways(addGuardhouse(VILLA))[0][1]);
  it("hàng cột nhà chính đứng yên", () => {
    for (const k of VILLA.khoi)
      for (const axis of ["x", "y"] as const) expect(columnLines(d, k, axis)).toEqual(columnLines(VILLA, k, axis));
  });
  it("dời nhà phụ đứng sát sảnh thì cột, bậc của sảnh ở lại với nhà chính", () => {
    const near = { ...block, hcn: { ...block.hcn, x: 9.3, y: 0.5 } }; // gần cột sảnh, bậc hơn cả nhà chính
    const beside = { ...d, khoi: d.khoi.map((k) => (k.id === block.id ? near : k)) };
    expect(wholeHouse(beside, near).items).toMatchObject({ khoi: [near], cot: [], bac: [], ban_cong: [] });
    const main = wholeHouse(beside, beside.khoi[0]).items;
    expect([main.cot, main.bac]).toEqual([VILLA.cot, VILLA.bac]);
  });
  it("thêm tầng giống tầng 1: nhà phụ vẫn một tầng", () => {
    const r = copyStorey(d, "T1") as Edit;
    const after = previewDesign(d, r.ops);
    expect(after.khoi.find((k) => k.id === block.id)).toEqual(block);
    expect(after.phong.filter((p) => p.ten.startsWith("Phòng bảo vệ"))).toHaveLength(1);
    expect(after.mai!.filter((m) => overlaps(m.hcn, block.hcn)).map((m) => m.tren_tang)).toEqual(["T1"]);
  });
  it("thêm tầng hầm: không đào dưới nhà phụ", () => {
    const after = previewDesign(d, (addBasement(d) as Edit).ops);
    const dug = after.khoi.filter((k) => after.tang.find((t) => t.id === k.tu_tang)?.ham);
    expect(dug).toHaveLength(VILLA.khoi.length);
    expect(dug.some((k) => overlaps(k.hcn, block.hcn))).toBe(false);
  });
  it("nút của nhà phụ: không thêm khối áp vào, xoá phòng là xoá cả nhà phụ", () => {
    expect(itemActions(d, block.id).map((h) => h.label)).toEqual(["Nhân bản khối", "Xoá khối"]);
    const room = d.phong.at(-1)!;
    const remove = itemActions(d, room.id).find((h) => h.label === "Xoá nhà phụ này")!;
    const after = previewDesign(d, (remove.run() as Edit).ops);
    for (const muc of ["khoi", "phong", "cua", "mai"] as const)
      expect(after[muc]!.map((x) => x.id)).toEqual(VILLA[muc]!.map((x) => x.id));
  });
});
