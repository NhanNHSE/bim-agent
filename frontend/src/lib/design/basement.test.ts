import { describe, expect, it } from "vitest";
import { itemActions } from "./actions";
import { addBasement, addRamp } from "./basement";
import { addCrane, isHall } from "./cranes";
import { previewDesign, type ActionResult, type Choices, type Edit } from "./ops";
import { NHA, P, sample } from "./testHouse";
import type { BanThietKe } from "./types";

const only = (r: ActionResult | Choices): Edit => {
  if (!("ops" in r)) throw new Error("error" in r ? r.error : r.question);
  return r;
};

describe("tầng hầm và dốc xe", () => {
  /** Nhà thử có buồng thang B mở cửa sang A; đất rộng đủ làm dốc. */
  const house: BanThietKe = {
    ...NHA,
    khu_dat: { rong_m: 34, dai_m: 12 },
    phong: [P("B", 6, 2, 5, 4, { loai: "thang", ten: "Cầu thang" }), ...NHA.phong.filter((p) => p.id !== "B")],
  };
  const dug = previewDesign(house, only(addBasement(house)).ops);
  const basement = dug.tang[0];

  it("hầm nằm dưới cả nhà, thang kéo thẳng xuống, chỗ còn lại để xe và thông nhau", () => {
    expect([basement.ham, basement.cao_m, dug.tang.map((t) => t.id).slice(1)]).toEqual([true, 3, ["T1", "T2"]]);
    const block = dug.khoi.at(-1)!;
    expect([block.hcn, block.tu_tang, block.den_tang]).toEqual([house.khoi[0].hcn, basement.id, basement.id]);
    const rooms = dug.phong.filter((p) => p.tang === basement.id);
    expect(rooms.map((p) => p.loai).sort()).toEqual(["de_xe", "de_xe", "thang"]);
    expect(rooms.reduce((sum, p) => sum + p.hcn.rong * p.hcn.sau, 0)).toBeCloseTo(80);
    expect(rooms.filter((p) => p.loai === "de_xe").every((p) => p.mo_thong?.length === 1)).toBe(true);
  });
  it("buồng thang dưới hầm có cửa đúng chỗ tầng trên có cửa, thấp vừa dưới dầm", () => {
    const shaft = dug.phong.find((p) => p.tang === basement.id && p.loai === "thang")!;
    const doors = dug.cua!.filter((c) => c.phong === shaft.id);
    expect(doors.map((c) => [c.canh, c.cach_m, c.cao_m])).toEqual([["trai", 2, 2]]);
  });
  it("thang chạy ngang mở thông ra hành lang bên phải thì dưới hầm cũng mở về phía đó", () => {
    const open: BanThietKe = {
      ...NHA, cua: [], bac: [],
      phong: [
        P("B", 1, 2, 6, 4, { loai: "thang", mo_thong: ["H"] }), P("A", 1, 6, 6, 4), P("H", 7, 2, 4, 8, { loai: "hanh_lang" }),
        ...NHA.phong.filter((p) => p.tang === "T2"),
      ],
    };
    const d = previewDesign(open, only(addBasement(open)).ops);
    const rooms = d.phong.filter((p) => p.tang === d.tang[0].id);
    const shaft = rooms.find((p) => p.loai === "thang")!;
    expect(shaft.mo_thong!.map((id) => rooms.find((p) => p.id === id)!.hcn.x)).toEqual([7]);
  });
  it("chưa có cầu thang thì không đào hầm", () => {
    expect(addBasement(NHA)).toHaveProperty("error");
  });
  it("dốc xe không quá 15 %, đầu thấp chạm tường hầm, không chắn cửa", () => {
    const r = only(addRamp(dug, basement.id)); // chỉ bên phải đủ dài
    const ramp = previewDesign(dug, r.ops).doc_xe![0];
    expect(ramp).toMatchObject({ huong_xuong: "trai", tang: basement.id });
    expect(ramp.hcn.x).toBe(11);
    expect((3 - 0.45) / ramp.hcn.rong).toBeLessThanOrEqual(0.15 + 1e-9);
  });
  it("đất nông thì nói dốc phải dài bao nhiêu và đang có bao nhiêu", () => {
    const r = addRamp({ ...dug, khu_dat: { rong_m: 20, dai_m: 12 } }, basement.id);
    expect(r).toEqual({
      error: "Dốc xuống sâu 2,55 m phải dài 17 m để không dốc quá 15 %, mà quanh nhà chỗ rộng nhất chỉ có 9 m. " +
        "Nới khu đất, hoặc giảm chiều cao tầng hầm.",
    });
  });
  it("khối dưới đất chỉ có nút dốc xe và xoá", () => {
    expect(itemActions(dug, dug.khoi.at(-1)!.id).map((a) => a.label)).toEqual(["Thêm dốc xe", "Xoá khối"]);
  });
});

describe("cầu trục", () => {
  const factory = sample("nha-xuong");
  const block = (id: string) => factory.khoi.find((k) => k.id === id)!;

  it("chỉ khối xưởng một không gian mới có", () => {
    expect(factory.khoi.filter((k) => isHall(factory, k)).map((k) => k.id)).toEqual(["XA", "XB"]);
    expect(sample("truong-hoc").khoi.some((k) => isHall(sample("truong-hoc"), k))).toBe(false);
  });
  it("lấy nhịp còn trống, tải và cao độ ray theo cầu trục đang có", () => {
    const r = only(addCrane(factory, block("XA"))); // nhịp 2 đã có CT1
    expect(r.ops).toMatchObject([{ lam: "them", muc: "cau_truc", gia_tri: { khoi: "XA", nhip: 1, tai_trong_t: 5, cao_ray_m: 6.5 } }]);
    expect(addCrane(previewDesign(factory, r.ops), block("XA"))).toHaveProperty("error");
  });
  it("bỏ nhịp có văn phòng cao tới gần ray", () => {
    expect(only(addCrane(factory, block("XB"))).ops).toMatchObject([{ gia_tri: { khoi: "XB", nhip: 2 } }]);
    const low = { ...factory, khoi: factory.khoi.map((k) => (k.id === "VP" ? { ...k, den_tang: "T1" } : k)) };
    const r = addCrane(low, block("XB"));
    expect("choices" in r && r.choices.map((c) => c.label)).toEqual(["Nhịp 1", "Nhịp 2"]);
  });
  it("xưởng thấp quá thì nói cần cao bao nhiêu", () => {
    const low = { ...factory, tang: factory.tang.map((t) => ({ ...t, cao_m: 2 })) };
    expect(addCrane(low, block("XA"))).toEqual({
      error: "Khối này cao 4 m tới đỉnh cột. Cần ít nhất 4,5 m mới đủ chỗ cho cầu trục.",
    });
  });
});
