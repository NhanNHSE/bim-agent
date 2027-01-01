import { describe, expect, it } from "vitest";
import { doorSlots, moveDoor, nearestPlace, shiftedDoors } from "./doorDrag";
import { doorCenter } from "./geometry";
import { previewDesign } from "./ops";
import { C, cua, NHA, phong, sample, SAMPLES } from "./testHouse";

describe("kéo cửa", () => {
  it("cửa trong nhà trượt trên tường, sang được tường ngăn khác, không ra tường ngoài", () => {
    const c = cua(NHA, "D1");
    const cho = doorSlots(NHA, c);
    expect(nearestPlace(NHA, c, cho, 6.1, 3)).toEqual({ phong: "B", canh: "trai", offset: 1 });
    expect(nearestPlace(NHA, c, cho, 9, 6.1)).toMatchObject({ phong: "B", canh: "sau", offset: 3 });
    expect(nearestPlace(NHA, c, cho, 1, 5)).toMatchObject({
      canh: "trai",
    }); // gần tường ngoài bên trái: vẫn ở tường ngăn
    const design = previewDesign(NHA, moveDoor(NHA, c, { phong: "B", canh: "sau", offset: 3 }));
    expect(cua(design, "D1")).toMatchObject({ phong: "B", canh: "sau", cach_m: 3 });
  });
  it("cửa sổ sang phòng khác, né cửa khác và góc nhà", () => {
    const c = cua(NHA, "W1");
    const cho = doorSlots(NHA, c);
    expect(nearestPlace(NHA, c, cho, 1, 2)).toMatchObject({ canh: "truoc", offset: 1 }); // góc nhà chừa 0,4 m
    expect(nearestPlace(NHA, c, cho, 11, 8)).toEqual({ phong: "C", canh: "phai", offset: 2 });
    for (const s of cho.filter((x) => x.phong === "B" && x.canh === "truoc"))
      expect(s.max <= 1.9 || s.min >= 5.1).toBe(true); // né W2
  });
  it("bậc tam cấp đúng giữa trước cửa thì đi theo cửa", () => {
    const design = { ...NHA, cua: [C("DC", "A", "truoc", 2.75, "cua_di", 1.2)] };
    const s = previewDesign(design, moveDoor(design, design.cua[0], { phong: "A", canh: "truoc", offset: 3.25 }));
    expect(s.bac![0].hcn).toEqual({ x: 3.5, y: 1.1, rong: 1.5, sau: 0.9 });
    expect(moveDoor(design, design.cua[0], { phong: "A", canh: "truoc", offset: 2.75 })).toEqual([]);
  });
  it("nhận ra cửa máy chủ dời thêm để né cột", () => {
    const saved = { ...NHA, cua: NHA.cua!.map((c) => (c.id === "W1" ? { ...c, cach_m: 1.7 } : c)) };
    expect(shiftedDoors(NHA, saved)).toEqual(["W1"]);
    expect(shiftedDoors(NHA, NHA)).toEqual([]);
  });
});

describe("mọi cửa của 6 căn mẫu", () => {
  it.each(SAMPLES)("%s", (ten) => {
    const design = sample(ten);
    for (const c of design.cua ?? []) {
      const h = phong(design, c.phong).hcn;
      const cho = doorSlots(design, c);
      // bấm đúng chỗ cửa đang đứng thì cửa không tự nhảy đi quá một bước
      const [x, y] = ["truoc", "sau"].includes(c.canh)
        ? [h.x + doorCenter(c, h), c.canh === "truoc" ? h.y : h.y + h.sau]
        : [c.canh === "trai" ? h.x : h.x + h.rong, h.y + doorCenter(c, h)];
      const v = nearestPlace(design, c, cho, x, y);
      expect([v.phong, v.canh], c.id).toEqual([c.phong, c.canh]);
      expect(Math.abs(v.offset - doorCenter(c, h)), c.id).toBeLessThan(0.11);
    }
  });
});
