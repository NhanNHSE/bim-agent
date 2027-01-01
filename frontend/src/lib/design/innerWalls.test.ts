import { describe, expect, it } from "vitest";
import { doorCenter } from "./geometry";
import { innerWalls, moveInnerWall } from "./innerWalls";
import { previewDesign, undoOps } from "./ops";
import { cua, NHA, P, phong, sample, SAMPLES } from "./testHouse";
import type { BanThietKe, HCN } from "./types";
import { snapWall, wallLines } from "./walls";

const tuong = (design: BanThietKe, ma: string, tang = "T1") => innerWalls(design, tang).find((t) => t.id === ma)!;

describe("kéo tường ngăn", () => {
  it("tường dài chạm hai phòng một bên thì dời cả ba phòng cùng lúc", () => {
    expect(innerWalls(NHA, "T1").map((t) => t.id)).toEqual(["x|A|B+C", "y|B|C"]);
    const design = previewDesign(NHA, moveInnerWall(NHA, tuong(NHA, "x|A|B+C"), 5.5));
    expect(phong(design, "A").hcn).toEqual({ x: 1, y: 2, rong: 4.5, sau: 8 });
    expect(phong(design, "B").hcn).toEqual({ x: 5.5, y: 2, rong: 5.5, sau: 4 });
    expect(phong(design, "C").hcn).toEqual({ x: 5.5, y: 6, rong: 5.5, sau: 4 });
  });
  it("cửa trên tường đi theo tường, cửa ở tường khác đứng yên tại chỗ thật", () => {
    const design = previewDesign(NHA, moveInnerWall(NHA, tuong(NHA, "x|A|B+C"), 5.5));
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
    expect(moveInnerWall(thang, tuong(thang, "x|A|B"), 5)).toEqual([]);
    const chuL = { ...NHA, phong: [P("A", 1, 2, 5, 8), P("B", 6, 2, 5, 4)] };
    expect(tuong(chuL, "x|A|B").lockedReason).toContain("tường ngoài");
  });
  it("kéo đi rồi kéo về chỗ cũ thì phòng như ban đầu", () => {
    const di = previewDesign(NHA, moveInnerWall(NHA, tuong(NHA, "x|A|B+C"), 5.35));
    const ve = previewDesign(di, moveInnerWall(di, tuong(di, "x|A|B+C"), 6));
    expect(ve.phong).toEqual(NHA.phong);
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
    const sau = previewDesign(NHA, moveInnerWall(NHA, tuong(NHA, "x|A|B+C"), 5.5));
    expect(undoOps(sau, NHA).map((o) => [o.lam, o.muc])).toEqual([["thay", "phong"], ["thay", "cua"]]);
    expect(undoOps({ ...NHA, cot: [{ id: "C1", x: 1, y: 1, tang: "T1" }] }, NHA)).toEqual([
      { lam: "thay", muc: "cot", gia_tri: [] },
    ]);
    expect(undoOps(NHA, NHA)).toEqual([]);
  });
});

describe("mọi tường ngăn của 6 căn mẫu", () => {
  const dt = (ds: HCN[]) => ds.reduce((a, h) => a + h.rong * h.sau, 0);
  it.each(SAMPLES)("%s", (ten) => {
    const design = sample(ten);
    let keoDuoc = 0;
    for (const { id } of design.tang)
      for (const t of innerWalls(design, id)) {
        if (t.lockedReason) {
          expect(t.lockedReason).toMatch(/\.$/);
          continue;
        }
        keoDuoc++;
        expect(t.min <= t.v && t.v <= t.max, t.id).toBe(true);
        for (const v of [t.min, t.max]) {
          const s = previewDesign(design, moveInnerWall(design, t, v));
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
  });
});
