import { describe, expect, it } from "vitest";
import { doorSlots, movableWalls, moveDoor, moveWall, nearestPlace, snapWall, wallLines } from "./drag";
import { doorCenter } from "./geometry";
import { previewDesign, undoOps } from "./ops";
import type { BanThietKe, Cua, HCN, Phong } from "./types";

const P = (id: string, x: number, y: number, rong: number, sau: number, them: Partial<Phong> = {}): Phong => ({
  id, ten: `Phòng ${id}`, tang: "T1", loai: "ngu", hcn: { x, y, rong, sau }, ...them,
});
const C = (id: string, phong: string, canh: string, cach_m: number | null, loai: Cua["loai"] = "cua_di", rong_m = 0.9): Cua => ({
  id, loai, mau: loai === "cua_di" ? "go" : "vom", phong, canh, cach_m, rong_m, cao_m: 2,
});
/** Tầng 1: A bên trái suốt chiều sâu; B, C bên phải chồng nhau. Tầng 2: một tường lệch 0,1 m so với tầng 1. */
const NHA: BanThietKe = {
  tieu_de: "Nhà thử",
  khu_dat: { rong_m: 14, dai_m: 12 },
  tang: [{ id: "T1", ten: "Tầng 1", cao_m: 3.3 }, { id: "T2", ten: "Tầng 2", cao_m: 3.3 }],
  khoi: [{ id: "K", hcn: { x: 1, y: 2, rong: 10, sau: 8 }, tu_tang: "T1", den_tang: "T2" }],
  phong: [
    P("A", 1, 2, 5, 8), P("B", 6, 2, 5, 4), P("C", 6, 6, 5, 4),
    P("D", 1, 2, 5.62, 8, { tang: "T2" }), P("E", 6.62, 2, 4.38, 8, { tang: "T2" }),
  ],
  cua: [
    C("D1", "B", "trai", 2), C("W1", "A", "truoc", 1.5, "cua_so", 1.2), C("W2", "B", "truoc", 3.5, "cua_so", 1.2),
    C("W3", "C", "sau", null, "cua_so", 1),
  ],
  bac: [{ id: "BAC", hcn: { x: 3, y: 1.1, rong: 1.5, sau: 0.9 }, huong_xuong: "truoc" }],
};
const phong = (design: BanThietKe, id: string) => design.phong.find((p) => p.id === id)!;
const cua = (design: BanThietKe, id: string) => design.cua!.find((c) => c.id === id)!;
const tuong = (design: BanThietKe, ma: string, tang = "T1") => movableWalls(design, tang).find((t) => t.id === ma)!;

describe("kéo tường ngăn", () => {
  it("tường dài chạm hai phòng một bên thì dời cả ba phòng cùng lúc", () => {
    expect(movableWalls(NHA, "T1").map((t) => t.id)).toEqual(["x|A|B+C", "y|B|C"]);
    const design = previewDesign(NHA, moveWall(NHA, tuong(NHA, "x|A|B+C"), 5.5));
    expect(phong(design, "A").hcn).toEqual({ x: 1, y: 2, rong: 4.5, sau: 8 });
    expect(phong(design, "B").hcn).toEqual({ x: 5.5, y: 2, rong: 5.5, sau: 4 });
    expect(phong(design, "C").hcn).toEqual({ x: 5.5, y: 6, rong: 5.5, sau: 4 });
  });
  it("cửa trên tường đi theo tường, cửa ở tường khác đứng yên tại chỗ thật", () => {
    const design = previewDesign(NHA, moveWall(NHA, tuong(NHA, "x|A|B+C"), 5.5));
    expect(cua(design, "D1")).toEqual(cua(NHA, "D1"));
    expect(cua(design, "W1").cach_m).toBe(1.5);
    expect(cua(design, "W2").cach_m).toBe(4); // x = 9,5 như cũ
    expect(cua(design, "W3").cach_m).toBe(3); // trước đó để trống (giữa cạnh, x = 8,5)
  });
  it("dừng trước cửa của tường vuông góc và trước khi phòng quá hẹp, có nói lý do", () => {
    const t = tuong(NHA, "x|A|B+C");
    expect([t.min, t.max]).toEqual([3.25, 7.85]); // W1 hết ở 3,1; W3 bắt đầu ở 8
    expect(snapWall(NHA, t, 0)).toEqual({ v: 3.25, note: "Không kéo thêm được: vướng cửa sổ W1." });
    expect(snapWall(NHA, t, 20).note).toBe("Không kéo thêm được: vướng cửa sổ W3.");
    const n = tuong({ ...NHA, cua: [] }, "y|B|C");
    expect([n.min, n.max, n.minReason]).toEqual([2.9, 9.1, "Phòng B sẽ hẹp dưới 0,9 m"]);
  });
  it("bước 5 cm, bắt dính vào hàng tường tầng trên", () => {
    const t = tuong(NHA, "x|A|B+C");
    expect(snapWall(NHA, t, 5.32)).toEqual({ v: 5.3, note: "" });
    expect(snapWall(NHA, t, 6.55)).toEqual({ v: 6.62, note: "Thẳng hàng với tường tầng 2." });
  });
  it("tường buồng thang và tường nối liền tường ngoài thì khoá, có lý do", () => {
    const thang = { ...NHA, phong: [P("A", 1, 2, 5, 8, { loai: "thang" }), P("B", 6, 2, 5, 8)] };
    expect(tuong(thang, "x|A|B").lockedReason).toContain("phải thẳng hàng giữa các tầng");
    expect(moveWall(thang, tuong(thang, "x|A|B"), 5)).toEqual([]);
    const chuL = { ...NHA, phong: [P("A", 1, 2, 5, 8), P("B", 6, 2, 5, 4)] };
    expect(tuong(chuL, "x|A|B").lockedReason).toContain("tường ngoài");
  });
  it("kéo đi rồi kéo về chỗ cũ thì phòng như ban đầu", () => {
    const di = previewDesign(NHA, moveWall(NHA, tuong(NHA, "x|A|B+C"), 5.35));
    const ve = previewDesign(di, moveWall(di, tuong(di, "x|A|B+C"), 6));
    expect(ve.phong).toEqual(NHA.phong);
  });
});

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
});

describe("vẽ và hoàn tác", () => {
  it("nét tường: ngoài, ngăn, mở thông", () => {
    const design = { ...NHA, phong: NHA.phong.map((p) => (p.id === "B" ? { ...p, mo_thong: ["C"] } : p)) };
    const net = wallLines(design, "T1");
    const tong = (k: string) =>
      net.filter((n) => n.kind === k).reduce((a, n) => a + Math.abs(n.a[0] - n.b[0]) + Math.abs(n.a[1] - n.b[1]), 0);
    expect([tong("outer"), tong("inner"), tong("open")]).toEqual([36, 8, 5]);
  });
  it("hoàn tác: chỉ thay mục đã đổi, mục chưa từng có thì về trống", () => {
    const sau = previewDesign(NHA, moveWall(NHA, tuong(NHA, "x|A|B+C"), 5.5));
    expect(undoOps(sau, NHA).map((o) => [o.lam, o.muc])).toEqual([["thay", "phong"], ["thay", "cua"]]);
    expect(undoOps({ ...NHA, cot: [{ id: "C1", x: 1, y: 1, tang: "T1" }] }, NHA)).toEqual([
      { lam: "thay", muc: "cot", gia_tri: [] },
    ]);
    expect(undoOps(NHA, NHA)).toEqual([]);
  });
});

describe("mọi tường, mọi cửa của 6 căn mẫu", () => {
  const can = import.meta.glob<BanThietKe>("../../../../designs/*-mau.json", { eager: true, import: "default" });
  const dt = (ds: HCN[]) => ds.reduce((a, h) => a + h.rong * h.sau, 0);
  it.each(["biet-thu", "chung-cu", "van-phong", "truong-hoc", "chua", "nha-xuong"])("%s", (ten) => {
    const design = can[`../../../../designs/${ten}-mau.json`];
    let keoDuoc = 0;
    for (const { id } of design.tang)
      for (const t of movableWalls(design, id)) {
        if (t.lockedReason) {
          expect(t.lockedReason).toMatch(/\.$/);
          continue;
        }
        keoDuoc++;
        expect(t.min <= t.v && t.v <= t.max, t.id).toBe(true);
        for (const v of [t.min, t.max]) {
          const s = previewDesign(design, moveWall(design, t, v));
          expect(dt(s.phong.map((p) => p.hcn)), t.id).toBeCloseTo(dt(design.phong.map((p) => p.hcn)), 4);
          for (const c of s.cua ?? []) {
            const h = phong(s, c.phong).hcn;
            const L = ["truoc", "sau"].includes(c.canh) ? h.rong : h.sau;
            expect(
              doorCenter(c, h) - c.rong_m / 2 > -0.001 && doorCenter(c, h) + c.rong_m / 2 < L + 0.001,
              `${t.id} ${c.id}`,
            ).toBe(true);
          }
        }
      }
    if (ten !== "chua") expect(keoDuoc).toBeGreaterThanOrEqual(2);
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
