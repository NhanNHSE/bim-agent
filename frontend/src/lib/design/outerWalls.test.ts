import { describe, expect, it } from "vitest";
import { resizeBays } from "./buildingLines";
import { doorCenter } from "./geometry";
import { previewDesign } from "./ops";
import { describeOuterMove, moveOuterWall, outerWalls, type OuterWall } from "./outerWalls";
import { C, cua, NHA, P, phong, sample, SAMPLES } from "./testHouse";
import type { BanThietKe, HCN } from "./types";
import { snapWall } from "./walls";

/** Tường ngoài của một tầng theo trục và toạ độ. */
const wall = (design: BanThietKe, axis: "x" | "y", v: number, tang = "T1") =>
  outerWalls(design, tang).find((w) => w.axis === axis && Math.abs(w.v - v) < 1e-6)!;
const move = (design: BanThietKe, w: OuterWall, v: number) => previewDesign(design, moveOuterWall(design, w, v));
const item = <T extends { id: string }>(items: T[] | undefined, id: string) => items!.find((x) => x.id === id)!;

describe("kéo tường ngoài", () => {
  it("nhà một khối có bốn tường ngoài, gọi tên theo phía và phòng", () => {
    expect(outerWalls(NHA, "T1").map((w) => w.name)).toEqual([
      "Tường ngoài bên trái: Phòng A", "Tường ngoài bên phải: Phòng B, Phòng C",
      "Tường ngoài phía trước: Phòng A, Phòng B", "Tường ngoài phía sau: Phòng A, Phòng C",
    ]);
  });
  it("dời khối nhà và phòng ở cả hai tầng; cửa ở tường khác đứng yên tại chỗ thật", () => {
    const s = move(NHA, wall(NHA, "x", 1), 0.5);
    expect(s.khoi[0].hcn).toEqual({ x: 0.5, y: 2, rong: 10.5, sau: 8 });
    expect(phong(s, "A").hcn).toEqual({ x: 0.5, y: 2, rong: 5.5, sau: 8 });
    expect(phong(s, "D").hcn).toEqual({ x: 0.5, y: 2, rong: 6.12, sau: 8 });
    expect(phong(s, "B").hcn).toEqual(phong(NHA, "B").hcn);
    expect(cua(s, "W1").cach_m).toBe(2); // x = 2,5 như cũ
  });
  it("dừng ở ranh đất, trước cửa của tường vuông góc, và khi phòng còn 0,9 m", () => {
    const left = wall(NHA, "x", 1);
    expect([left.min, left.max]).toEqual([0.15, 1.6]); // W1 bắt đầu ở x = 1,9
    expect(snapWall(NHA, left, -3).note).toBe("Không kéo thêm được: chạm ranh đất.");
    expect(snapWall(NHA, left, 9).note).toBe("Không kéo thêm được: vướng cửa sổ W1.");
    const back = wall(NHA, "y", 10);
    expect([back.min, back.max, back.minReason]).toEqual([6.9, 11.85, "Phòng C sẽ hẹp dưới 0,9 m"]);
  });
  it("mái dốc vươn ra ngoài tường thì dừng sớm hơn, mái bằng thì không", () => {
    const roofed = (kieu?: string) =>
      wall({ ...NHA, mai: [{ id: "M", hcn: NHA.khoi[0].hcn, tren_tang: "T2", kieu, vuon_m: 0.6 }] }, "x", 1);
    expect([roofed().min, roofed().minReason]).toEqual([0.6, "mái M vươn tới ranh đất"]);
    expect(roofed("bang").min).toBe(0.15);
  });
  it("mái, ban công, cột hiên và bậc đi theo; mục đi theo không được ra khỏi đất", () => {
    const design: BanThietKe = {
      ...NHA,
      mai: [{ id: "M", hcn: NHA.khoi[0].hcn, tren_tang: "T2" }],
      ban_cong: [
        { id: "HIEN", ten: "Hiên", tang: "T1", hcn: { x: 6, y: 0.9, rong: 4, sau: 1.1 } },
        { id: "BC", ten: "Ban công", tang: "T2", hcn: { x: 6, y: 0.9, rong: 4, sau: 1.1 } },
      ],
      cot: [{ id: "C1", x: 6.2, y: 1.1, tang: "T1" }, { id: "C2", x: 2, y: 0.5, tang: "T1" }],
      bac: [{ id: "B1", hcn: { x: 7, y: 0.3, rong: 1.5, sau: 0.6 }, huong_xuong: "truoc" }],
    };
    const front = wall(design, "y", 2);
    expect(front.min).toBe(1.7); // bậc cách ranh đất 0,3 m
    expect(front.minReason).toBe("bậc B1 chạm ranh đất");
    const s = move(design, front, 2.5);
    expect(s.mai![0].hcn).toEqual({ x: 1, y: 2.5, rong: 10, sau: 7.5 });
    expect(s.ban_cong!.map((b) => b.hcn.y)).toEqual([1.4, 1.4]);
    expect(s.bac![0].hcn.y).toBe(0.8);
    expect([s.cot![0].y, s.cot![1].y]).toEqual([1.6, 0.5]); // cột C2 đứng riêng ngoài sân
    expect(describeOuterMove(design, front, 2.5)).toBe(
      "Thu vào 0,5 m, nhà sâu 7,5 m, sàn bớt 10 m². Đi theo: 2 tầng, mái, hiên, ban công, bậc, cột.");
  });
  it("nhà chữ L: tường nối liền tường ngăn thì hai cánh nhà đổi cùng lúc", () => {
    const design: BanThietKe = {
      ...NHA, cua: [], bac: [],
      khoi: [
        { id: "K1", hcn: { x: 1, y: 2, rong: 5, sau: 8 }, tu_tang: "T1", den_tang: "T1" },
        { id: "K2", hcn: { x: 6, y: 2, rong: 5, sau: 4 }, tu_tang: "T1", den_tang: "T1" },
      ],
      phong: [P("A", 1, 2, 5, 8), P("B", 6, 2, 5, 4)],
    };
    const inner = wall(design, "x", 6); // tường phải của A: nửa sau là tường ngoài, nửa trước giáp B
    expect(inner.spans).toEqual([[2, 10]]);
    const s = move(design, inner, 6.5);
    expect(s.khoi.map((k) => [k.hcn.x, k.hcn.rong])).toEqual([[1, 5.5], [6.5, 4.5]]);
    expect(s.phong.map((p) => [p.hcn.x, p.hcn.rong])).toEqual([[1, 5.5], [6.5, 4.5]]);
  });
  it("tầng trên lùi vào: tầng dưới không thu quá tường tầng trên, tầng trên không nới quá mép tầng dưới", () => {
    const design: BanThietKe = {
      ...NHA, cua: [], bac: [],
      khoi: [
        { id: "K1", hcn: { x: 1, y: 2, rong: 10, sau: 8 }, tu_tang: "T1", den_tang: "T1" },
        { id: "K2", hcn: { x: 1, y: 4, rong: 10, sau: 6 }, tu_tang: "T2", den_tang: "T2" },
      ],
      phong: [P("A", 1, 2, 10, 8), P("D", 1, 4, 10, 6, { tang: "T2" })],
    };
    const lower = wall(design, "y", 2);
    expect([lower.max, lower.maxReason]).toEqual([4, "tầng 2 phía trên sẽ hẫng"]);
    const upper = wall(design, "y", 4, "T2");
    expect([upper.min, upper.minReason]).toEqual([2, "tầng 1 phía dưới chỉ tới đó, tường sẽ hẫng"]);
    expect(move(design, upper, 3).khoi[0].hcn).toEqual(design.khoi[0].hcn);
    expect(move(design, wall(design, "y", 10), 9).khoi.map((k) => k.hcn.sau)).toEqual([7, 5]); // mặt sau thẳng hàng
  });
  it("buồng thang chạm tường: mọi tầng cùng dời thì kéo được, lệch tầng thì khoá", () => {
    const stairs = (sau: number): BanThietKe => ({
      ...NHA, cua: [], bac: [],
      phong: [
        P("A", 1, 2, 10, 4), P("TH1", 1, 6, 10, 4, { loai: "thang" }),
        P("D", 1, 2, 10, 4, { tang: "T2" }), P("TH2", 1, 6, 10, sau, { tang: "T2", loai: "thang" }),
        ...(sau < 4 ? [P("E", 1, 6 + sau, 10, 4 - sau, { tang: "T2" })] : []),
      ],
    });
    expect(wall(stairs(4), "y", 10).lockedReason).toBeNull();
    expect(wall(stairs(3), "y", 10).lockedReason).toContain("phải thẳng hàng giữa các tầng");
    expect(moveOuterWall(stairs(3), wall(stairs(3), "y", 10), 11)).toEqual([]);
  });
  it("ban công ở tường vuông góc giữ tường lại; khối nhà khác đứng trước thì dừng cách 0,6 m", () => {
    const design: BanThietKe = {
      ...NHA, cua: [], bac: [],
      ban_cong: [{ id: "BC", ten: "Ban công", tang: "T2", hcn: { x: 2, y: 1, rong: 6, sau: 1 } }],
      khoi: [...NHA.khoi, { id: "KHO", hcn: { x: 12.5, y: 2, rong: 1, sau: 3 }, tu_tang: "T1", den_tang: "T1" }],
      phong: [...NHA.phong, P("KHO-1", 12.5, 2, 1, 3)],
    };
    const right = wall(design, "x", 11);
    expect([right.min, right.minReason]).toEqual([8, "vướng ban công"]);
    expect([right.max, right.maxReason]).toEqual([11.9, "sát khối nhà KHO"]);
  });
  it("cửa trên tường đang kéo vẫn đúng chỗ dọc tường", () => {
    const design = { ...NHA, cua: [C("W", "C", "phai", 1.5, "cua_so")] };
    expect(cua(move(design, wall(design, "x", 11), 12), "W")).toEqual(design.cua[0]);
  });
});

describe("nhịp cột của khối", () => {
  it("chỉ gian ngoài cùng đổi", () => {
    expect(resizeBays([4.5, 4.5, 3.2], false, 0.8, false)).toEqual([4.5, 4.5, 4]);
    expect(resizeBays([2.2, 4.8, 2.4], true, -0.3, false)).toEqual([1.9, 4.8, 2.4]);
  });
  it("gian rộng quá thì chia, hẹp quá thì nhập; khối có cầu trục giữ nguyên số gian", () => {
    expect(resizeBays([8, 8, 8], false, 5, false)).toEqual([8, 8, 6.5, 6.5]);
    expect(resizeBays([8, 8, 8], true, -7.5, false)).toEqual([8.5, 8]);
    expect(resizeBays([8, 8, 8], false, 5, true)).toEqual([8, 8, 13]);
    expect(resizeBays([9, 9], false, 3.5, false)).toEqual([9, 6.25, 6.25]); // quá 12 m là phải khung thép
  });
});

describe("mọi tường ngoài của 6 căn mẫu", () => {
  const area = (hs: HCN[]) => hs.reduce((a, h) => a + h.rong * h.sau, 0);
  it.each(SAMPLES)("%s", (name) => {
    const design = sample(name);
    let movable = 0;
    for (const { id, giong_tang } of design.tang) {
      if (giong_tang) continue;
      for (const w of outerWalls(design, id)) {
        if (w.lockedReason) {
          expect(w.lockedReason).toMatch(/\.$/);
          continue;
        }
        movable++;
        for (const v of [w.min, w.max]) {
          const s = move(design, w, v);
          const label = `${w.name} → ${v}`;
          for (const k of s.khoi)
            for (const [bays, size] of [[k.nhip_x_m, k.hcn.rong], [k.nhip_y_m, k.hcn.sau]] as const)
              if (bays) expect(bays.reduce((a, b) => a + b, 0), label).toBeCloseTo(size, 2);
          for (const c of s.cua ?? []) {
            const h = phong(s, c.phong).hcn;
            const length = ["truoc", "sau"].includes(c.canh) ? h.rong : h.sau;
            expect(doorCenter(c, h) - c.rong_m / 2, `${label} ${c.id}`).toBeGreaterThan(-0.001);
            expect(doorCenter(c, h) + c.rong_m / 2, `${label} ${c.id}`).toBeLessThan(length + 0.001);
          }
          // kéo đi rồi kéo về chỗ cũ thì phòng, khối, mái như ban đầu
          const back = outerWalls(s, id).find((x) => x.id === w.id);
          if (!back) continue; // kéo tới thẳng hàng với tường khác: từ đó hai tường nhập một
          const home = move(s, back, w.v);
          expect(area(home.phong.map((p) => p.hcn)), label).toBeCloseTo(area(design.phong.map((p) => p.hcn)), 4);
          for (const k of ["khoi", "phong", "mai", "ban_cong", "bac"] as const)
            expect((home[k] ?? []).map((x) => x.hcn), `${label} ${k}`).toEqual((design[k] ?? []).map((x) => x.hcn));
        }
      }
    }
    expect(movable).toBeGreaterThanOrEqual(3);
  });
  it("biệt thự: mặt sau ba khối dời cùng lúc, mái và sân thượng theo", () => {
    const design = sample("biet-thu");
    const s = move(design, wall(design, "y", 16), 16.5);
    expect(s.khoi.map((k) => k.hcn.y + k.hcn.sau)).toEqual([16.5, 16.5, 16.5]);
    expect(s.mai!.map((m) => m.hcn.y + m.hcn.sau)).toEqual([16.5, 16.5]);
    expect(item(s.ban_cong, "SAN-THUONG").hcn.sau).toBe(9.9);
    expect(item(s.bac, "BAC-sau").hcn.y).toBe(16.5);
  });
  it("biệt thự: mặt trước khối giữa kéo theo sảnh, ban công, bốn cột và bậc", () => {
    const design = sample("biet-thu");
    const front = wall(design, "y", 5.8);
    const s = move(design, front, 5.3);
    expect(s.cot!.map((c) => c.y)).toEqual([3.8, 3.8, 3.8, 3.8]);
    expect(["SANH", "BC-giua"].map((id) => item(s.ban_cong, id).hcn.y)).toEqual([3.5, 3.5]);
    expect(item(s.bac, "BAC-truoc").hcn.y).toBe(2.6);
  });
});
