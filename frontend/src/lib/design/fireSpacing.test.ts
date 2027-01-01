import { describe, expect, it } from "vitest";
import { addBlock } from "./addBlock";
import { copyHouse } from "./copyBlock";
import { fireKeeper, useOf, type NewHouse } from "./fireSpacing";
import { previewDesign, type ActionResult, type Choices } from "./ops";
import { addParking } from "./outbuildings";
import { sample } from "./testHouse";
import type { BanThietKe, HCN } from "./types";

const H = (x: number, y: number, rong: number, sau: number): HCN => ({ x, y, rong, sau });
const shed = (h: HCN): NewHouse => ({ blocks: [h], use: "san_xuat", storeys: 1 });
const hut = (h: HCN): NewHouse => ({ blocks: [h], use: "cong_cong", storeys: 1 });
const clear = (a: HCN, b: HCN) => Math.hypot(
  Math.max(0, a.x - b.x - b.rong, b.x - a.x - a.rong), Math.max(0, a.y - b.y - b.sau, b.y - a.y - a.sau));
const placed = (design: BanThietKe, r: ActionResult | Choices): BanThietKe[] =>
  ("choices" in r ? r.choices.map((c) => c.run()) : [r]).flatMap((x) => ("ops" in x ? [previewDesign(design, x.ops)] : []));
const lot = (design: BanThietKe, rong_m: number, dai_m: number): BanThietKe =>
  ({ ...design, khu_dat: { ...design.khu_dat, rong_m, dai_m } });

describe("khoảng cách chống cháy lan", () => {
  it("nhà xe hở cách trường học hơn 6 m; nhà bảo vệ thì được miễn vì cả khu nhỏ", () => {
    const keeps = fireKeeper(sample("truong-hoc")); // dãy sau: y từ 34
    expect(keeps(shed(H(2, 23, 15, 5)))).toBe(false);
    expect(keeps(shed(H(2, 22.9, 15, 5)))).toBe(true);
    expect(keeps(hut(H(2, 30, 3, 3)))).toBe(true);
  });
  it("khu trường lớn quá một khoang cháy, hay kho nằm ở chỗ tiếp giáp, thì nhà bảo vệ cũng phải đứng xa", () => {
    const school = sample("truong-hoc");
    const wide = { ...school, khoi: [...school.khoi, { ...school.khoi[0], id: "K-C", hcn: H(4, 150, 45.6, 9.6) }] };
    expect(fireKeeper(wide)(hut(H(2, 30, 3, 3)))).toBe(false);
    const corner = school.phong.find((p) => p.tang === "T1" && p.hcn.x === 4 && p.hcn.y === 34)!;
    const store = { ...school, phong: school.phong.map((p) => (p === corner ? { ...p, loai: "kho" } : p)) };
    expect(fireKeeper(store)(hut(H(4, 30, 3, 3)))).toBe(false);
  });
  it("chung cư và nhà xe của nó được miễn; nhà ở riêng lẻ nằm ngoài phạm vi quy chuẩn", () => {
    expect(fireKeeper(sample("chung-cu"))(shed(H(1, 5, 5, 10)))).toBe(true);
    expect(fireKeeper(sample("biet-thu"))(shed(H(1, 1, 3, 5)))).toBe(true);
  });
  it("nhà bảo vệ trong nhà máy tính như nhà công cộng, nhà xe tính như nhà kho", () => {
    const factory = sample("nha-xuong");
    expect(useOf(factory, factory.phong)).toBe("san_xuat");
    const keeps = fireKeeper(factory); // xưởng trước: x 14–62, y từ 16
    expect([keeps(shed(H(20, 9, 15, 5))), keeps(hut(H(20, 9, 3, 3)))]).toEqual([true, false]);
  });
  it("mọi chỗ gợi ý cho nhà xe đều đủ xa nhà công cộng", () => {
    for (const name of ["truong-hoc", "chua"]) {
      const design = sample(name);
      const all = placed(design, addParking(design));
      expect(all.length).toBeGreaterThan(0);
      for (const d of all)
        for (const k of design.khoi) expect(clear(d.khoi.at(-1)!.hcn, k.hcn)).toBeGreaterThan(6.09);
    }
  });
  it("sân văn phòng không đủ rộng thì nói vì sao và chỉ sang tầng hầm", () => {
    expect(addParking(sample("van-phong"))).toEqual({
      error: "Trên sân không còn chỗ cho nhà xe: cần khoảng trống 6 × 4 m, cách nhà 6,1 m để lửa không lan sang (QCVN 06), và " +
        "lối xe rộng 1,5 m từ đường vào. Có thể cho xe xuống tầng hầm: chọn tầng 1 rồi bấm Thêm tầng hầm.",
    });
  });
  it("nhân bản nhà xưởng: cách 9 m, đất hẹp thì không dưới 6,1 m, hẹp nữa thì nói cần thêm bao nhiêu", () => {
    const factory = sample("nha-xuong"); // rộng 96 m, từ x = 14
    const gaps = (d: BanThietKe) => {
      const r = copyHouse(d, d.khoi[0]);
      return "choices" in r ? r.choices.map((c) => c.label) : r;
    };
    expect(gaps(lot(factory, 230, 104))).toContain("Bên phải, cách 9 m");
    expect(gaps(lot(factory, 213.5, 104))).toContain("Bên phải, cách 6,4 m");
    expect(gaps(lot(factory, 210, 104))).toMatchObject({
      error: expect.stringContaining("vì hai nhà phải cách nhau 6,1 m để lửa không lan sang (QCVN 06). Sửa cỡ đất"),
    });
  });
  it("khối nối thêm vào nhà không tiến sát nhà xe đang có", () => {
    const school = sample("truong-hoc");
    const [withShed] = placed(school, addParking(school));
    const parking = withShed.khoi.at(-1)!;
    for (const host of school.khoi)
      for (const d of placed(withShed, addBlock(withShed, host)))
        expect(clear(d.khoi.at(-1)!.hcn, parking.hcn)).toBeGreaterThan(6.09);
  });
});
