import { describe, expect, it } from "vitest";
import { describeMove, moveEdit, moveOptions, moveTo, resizeBlock } from "./moveBlock";
import { roundMm } from "./geometry";
import { snapShift, type MoveRange } from "./moveRange";
import { previewDesign, type ActionResult, type Edit } from "./ops";
import { reachableRooms } from "./reachability";
import { C, cua, NHA, P, phong, sample, SAMPLES } from "./testHouse";
import type { BanThietKe } from "./types";

const edit = (r: ActionResult): Edit => {
  if ("error" in r) throw new Error(r.error);
  return r;
};
const range = (r: MoveRange | { error: string } | null): MoveRange => {
  if (!r || "error" in r) throw new Error(r ? r.error : "khối đứng riêng");
  return r;
};
const block = (d: BanThietKe, id: string) => d.khoi.find((k) => k.id === id)!;
const at = (reach: number) => ({ step: 0.05, reach });
const roomy: BanThietKe = { ...NHA, khu_dat: { rong_m: 30, dai_m: 30 } };

/** Nhà chữ L: khối K dài, khối N nhô ra phía trước ở đầu trái. */
const L: BanThietKe = {
  tieu_de: "Nhà chữ L",
  khu_dat: { rong_m: 24, dai_m: 20 },
  tang: [{ id: "T1", ten: "Tầng 1", cao_m: 3.3 }],
  khoi: [
    { id: "K", hcn: { x: 2, y: 8, rong: 20, sau: 6 }, tu_tang: "T1", den_tang: "T1" },
    { id: "N", hcn: { x: 2, y: 2, rong: 5, sau: 6 }, tu_tang: "T1", den_tang: "T1" },
  ],
  phong: [P("HL", 2, 8, 20, 6, { loai: "hanh_lang" }), P("N1", 2, 2, 5, 6)],
  cua: [
    C("D0", "HL", "sau", 18), C("D1", "N1", "sau", 2.5), C("W1", "N1", "truoc", 2.5, "cua_so"),
    C("W2", "HL", "truoc", 17, "cua_so", 1.2),
  ],
};

describe("dời cả nhà", () => {
  it("mọi thứ của nhà đi theo cùng một đoạn, cửa không phải sửa", () => {
    const { whole, alone } = moveOptions(roomy, roomy.khoi[0]);
    expect(alone).toBeNull(); // nhà một khối: chỉ có một cách dời
    const { ops } = edit(moveEdit(roomy, whole, { dx: 4, dy: 2.5 }));
    const d = previewDesign(roomy, ops);
    expect(block(d, "K").hcn).toEqual({ x: 5, y: 4.5, rong: 10, sau: 8 });
    expect(d.phong.map((p) => [p.hcn.x, p.hcn.y])).toEqual(NHA.phong.map((p) => [roundMm(p.hcn.x + 4), p.hcn.y + 2.5]));
    expect(d.bac![0].hcn).toMatchObject({ x: 7, y: 3.6 });
    expect(d.cua).toEqual(NHA.cua);
  });
  it("dừng ở ranh đất, bậc và mái cũng phải nằm trong đất", () => {
    const { whole } = moveOptions(roomy, roomy.khoi[0]);
    expect(snapShift(whole, -99, -99, at(0.1))).toEqual({
      dx: -0.85, dy: -1.1, note: "Không dời thêm được: chạm ranh đất.",
    });
  });
  it("nói dời bao xa, cách ranh đất bao nhiêu; bắt dính vào giữa khu đất", () => {
    const { whole } = moveOptions(roomy, roomy.khoi[0]);
    const s = snapShift(whole, 8.9, 0, at(0.3));
    expect(s).toMatchObject({ dx: 9, dy: 0 });
    expect(describeMove(roomy, whole, s)).toBe(
      "Dời sang phải 9 m. Cách đường 2 m, ranh trái 10 m, ranh phải 10 m, ranh sau 20 m. Nằm giữa bề ngang khu đất.");
  });
  it("không dời sát vào nhà khác, con trỏ kéo qua thì lấy chỗ gần nhất", () => {
    const two: BanThietKe = {
      ...roomy,
      khoi: [...roomy.khoi, { id: "K2", hcn: { x: 20, y: 2, rong: 5, sau: 8 }, tu_tang: "T1", den_tang: "T1" }],
      phong: [...roomy.phong, P("X", 20, 2, 5, 8)],
    };
    const { whole } = moveOptions(two, block(two, "K"));
    expect(whole.unit.items.khoi.map((k) => k.id)).toEqual(["K"]);
    const s = snapShift(whole, 9, 0, at(0.1));
    expect([s.dx, s.dy, s.note]).toEqual([8.4, 0, "Không dời thêm được: sát khối nhà K2."]);
    expect(snapShift(whole, 9, 15, at(0.1))).toMatchObject({ dx: 9, dy: 15 }); // đi vòng ra sau nhà kia thì được
  });
});

describe("dời một khối đang áp vào khối khác", () => {
  const alone = range(moveOptions(L, block(L, "N")).alone);

  it("chỉ trượt dọc mặt tường chung; cửa thông đi theo, cửa sổ bị che thì bỏ và báo", () => {
    expect(alone.unit.axes).toEqual(["x"]);
    const r = edit(moveEdit(L, alone, snapShift(alone, 15, -3, at(0.1))));
    const d = previewDesign(L, r.ops);
    expect(block(d, "N").hcn).toEqual({ x: 17, y: 2, rong: 5, sau: 6 });
    expect(phong(d, "N1")).toMatchObject({ ten: "Phòng N1", hcn: { x: 17, y: 2 } });
    expect(cua(d, "D1")).toEqual(cua(L, "D1")); // vẫn mở sang hành lang, ở chỗ mới
    expect(d.cua!.some((c) => c.id === "W2")).toBe(false);
    expect(r.note).toBe("Đã bỏ cửa sổ W2 vì chỗ giáp mới che mất, trổ cửa sổ khác cho phòng HL.");
  });
  it("chỉ gửi những gì đổi", () => {
    const { ops } = edit(moveEdit(L, alone, { dx: 3, dy: 0 }));
    expect(ops.map((o) => [o.lam, o.muc, "id" in o ? o.id : ""])).toEqual([["sua", "khoi", "N"], ["sua", "phong", "N1"]]);
  });
  it("cửa khai ở phòng của khối kia cũng dời theo khối", () => {
    const d: BanThietKe = { ...L, cua: [C("D0", "HL", "sau", 18), C("D1", "HL", "truoc", 2.5)] };
    const after = previewDesign(d, edit(moveEdit(d, range(moveOptions(d, block(d, "N")).alone), { dx: 4, dy: 0 })).ops);
    expect(cua(after, "D1")).toMatchObject({ phong: "N1", canh: "sau", cach_m: 2.5 });
  });
  it("dời khối kia đi thì cửa nối trổ lại chỗ khác, phòng vẫn có lối vào", () => {
    const hall = range(moveOptions(L, block(L, "K")).alone);
    const r = edit(moveEdit(L, hall, { dx: 2, dy: 0 })); // hành lang x 4–24, cửa D1 ở x 4,05–4,95
    const d = previewDesign(L, r.ops);
    expect(reachableRooms(d)).toEqual(new Set(["HL", "N1"]));
  });
  it("gõ số: trục không dời được thì nói vì sao, quá xa thì nói chỗ gần nhất", () => {
    expect(moveTo(L, alone, "y", 1)).toEqual({
      error: "Khối này áp vào khối K nên một mình nó chỉ dời được sang trái, sang phải. Muốn dời hướng khác thì chọn Cả nhà.",
    });
    expect(moveTo(L, alone, "x", 30)).toEqual({
      error: "Không dời được tới đó: chạm ranh đất. Gần nhất là 18,85 m.",
    });
    expect(block(previewDesign(L, edit(moveTo(L, alone, "x", 10)).ops), "N").hcn.x).toBe(10);
  });
  it("chung mái với khối bên cạnh thì bảo dời cả nhà", () => {
    const d: BanThietKe = { ...L, mai: [{ id: "M", hcn: { x: 2, y: 2, rong: 20, sau: 12 }, tren_tang: "T1", kieu: "bang" }] };
    expect(moveOptions(d, block(d, "N")).alone).toEqual({ error: "Khối N chung mái M với khối bên cạnh nên phải dời cả nhà." });
  });
});

describe("đổi cỡ khối bằng ô nhập", () => {
  it("kéo tường ngoài bên phải, phòng và cửa theo; mặt đó bị áp thì kéo bên trái", () => {
    const d = previewDesign(NHA, edit(resizeBlock(NHA, NHA.khoi[0], "x", 11)).ops);
    expect(block(d, "K").hcn).toEqual({ x: 1, y: 2, rong: 11, sau: 8 });
    expect(phong(d, "B").hcn).toEqual({ x: 6, y: 2, rong: 6, sau: 4 });
  });
  it("quá đất thì báo lý do", () => {
    expect(resizeBlock(NHA, NHA.khoi[0], "x", 20)).toEqual({ error: "Chưa đổi được bề rộng: chạm ranh đất." });
  });
});

describe.each(SAMPLES)("căn mẫu %s", (name) => {
  const d = sample(name);
  const shifts = [[-99, 0], [99, 0], [0, -99], [0, 99], [0.5, 0], [0, 2.4], [-3, 1]];

  it("dời cả nhà: giữ nguyên mọi khoảng cách trong nhà", () => {
    for (const k of d.khoi) {
      const { whole } = moveOptions(d, k);
      for (const [dx, dy] of shifts) {
        const s = snapShift(whole, dx, dy, at(0.2));
        const after = previewDesign(d, edit(moveEdit(d, whole, s)).ops);
        const back = (["khoi", "phong", "mai", "ban_cong", "bac"] as const).every((muc) => (d[muc] ?? []).every((x, n) => {
          const now = after[muc]![n].hcn;
          const moved = whole.unit.items[muc].some((m) => m.id === x.id);
          return Math.abs(now.x - x.hcn.x - (moved ? s.dx : 0)) < 2e-3 && Math.abs(now.y - x.hcn.y - (moved ? s.dy : 0)) < 2e-3;
        }));
        expect(back).toBe(true);
      }
    }
  });
  it("dời một khối: phòng nào trước tới được thì sau vẫn tới được, không đổi mã phòng", () => {
    for (const k of d.khoi) {
      const { alone } = moveOptions(d, k);
      if (!alone || "error" in alone) continue;
      for (const [dx, dy] of shifts) {
        const r = moveEdit(d, alone, snapShift(alone, dx, dy, at(0.2)));
        if ("error" in r) continue;
        const after = previewDesign(d, r.ops);
        expect(after.phong.map((p) => p.id).sort()).toEqual(d.phong.map((p) => p.id).sort());
        expect([...reachableRooms(d)].filter((id) => !reachableRooms(after).has(id))).toEqual([]);
      }
    }
  });
  it("gõ cỡ mới thì khối đúng cỡ đó", () => {
    for (const k of d.khoi)
      for (const [axis, side] of [["x", "rong"], ["y", "sau"]] as const) {
        const r = resizeBlock(d, k, axis, k.hcn[side] + 0.5);
        if ("error" in r) continue;
        expect(block(previewDesign(d, r.ops), k.id).hcn[side]).toBeCloseTo(k.hcn[side] + 0.5);
      }
  });
});
