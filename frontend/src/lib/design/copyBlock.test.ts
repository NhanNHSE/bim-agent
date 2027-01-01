import { describe, expect, it } from "vitest";
import { copyBlock, copyHouse, hasWiderHouse } from "./copyBlock";
import { previewDesign, type ActionResult, type Choices, type Edit } from "./ops";
import { C, NHA, P, sample } from "./testHouse";
import type { BanThietKe } from "./types";

/** Kết quả của nút; có nhiều cách thì lấy cách mang nhãn `label`. */
const only = (r: ActionResult | Choices, label = ""): Edit => {
  const choice = "choices" in r ? r.choices.find((c) => c.label === label) : undefined;
  const picked = choice ? choice.run() : r;
  if (!("ops" in picked)) throw new Error("error" in picked ? picked.error : picked.question);
  return picked;
};
const SAME = "Giống hệt khối gốc";
const MIRRORED = "Đối xứng với khối gốc";
const labels = (r: ActionResult | Choices) => ("choices" in r ? r.choices.map((c) => c.label) : []);
const block = (d: BanThietKe, id: string) => d.khoi.find((k) => k.id === id)!;

describe("nhân bản nhà đứng riêng", () => {
  const roomy: BanThietKe = { ...NHA, khu_dat: { rong_m: 30, dai_m: 12 } };

  it("đặt cách 6 m, chép phòng, cửa, bậc; tên phòng không trùng", () => {
    const r = only(copyBlock(roomy, roomy.khoi[0]), "Bên phải, cách 6 m");
    const d = previewDesign(roomy, r.ops);
    expect(block(d, r.select).hcn).toEqual({ x: 17, y: 2, rong: 10, sau: 8 });
    expect(d.phong).toHaveLength(2 * NHA.phong.length);
    expect(d.cua).toHaveLength(2 * NHA.cua!.length);
    expect(d.bac!.at(-1)!.hcn.x).toBe(19);
    expect(new Set(d.phong.map((p) => p.ten)).size).toBe(d.phong.length);
    expect(r.note).toBeUndefined();
  });
  it("đất hẹp hơn thì xích lại và nói rõ cách bao nhiêu", () => {
    const d = { ...roomy, khu_dat: { rong_m: 25.2, dai_m: 12 } };
    expect(only(copyBlock(d, d.khoi[0]), "Bên phải, cách 4 m").note).toBe("Hai nhà chỉ cách nhau 4 m vì khu đất không đủ rộng.");
  });
  it("không đủ đất thì nói thiếu mấy mét", () => {
    expect(copyBlock(NHA, NHA.khoi[0])).toEqual({
      error: "Khu đất không đủ chỗ cho một nhà nữa: cần rộng thêm khoảng 10,2 m, hoặc sâu thêm khoảng 9,2 m. " +
        "Sửa cỡ đất ở mục Khu đất rồi thử lại.",
    });
  });
  it("còn chỗ nhiều phía thì hỏi", () => {
    const d = { ...roomy, khu_dat: { rong_m: 30, dai_m: 30 } };
    expect(labels(copyBlock(d, d.khoi[0]))).toEqual(
      ["Bên phải, cách 6 m", "Bên phải, đối xứng, cách 6 m", "Phía sau, cách 6 m"]);
  });
  it("đối xứng: phòng, cửa, bậc đổi bên trái phải, cửa đổi cạnh", () => {
    const d = previewDesign(roomy, only(copyBlock(roomy, roomy.khoi[0]), "Bên phải, đối xứng, cách 6 m").ops);
    // khối gốc x 1–11, bản sao x 17–27: toạ độ x thành 28 − x
    const copies = d.phong.slice(NHA.phong.length);
    expect(copies.map((p) => [p.hcn.x, p.hcn.y])).toEqual([[22, 2], [17, 2], [17, 6], [21.38, 2], [17, 2]]);
    const doors = d.cua!.slice(NHA.cua!.length).map((c) => [c.canh, c.cach_m]);
    expect(doors).toEqual([["phai", 2], ["truoc", 3.5], ["truoc", 1.5], ["sau", null]]);
    expect(d.bac!.at(-1)).toMatchObject({ hcn: { x: 23.5, y: 1.1 }, huong_xuong: "truoc" });
  });
});

describe("nhân bản khối đang áp vào khối khác", () => {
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
      C("D1", "N1", "sau", 2.5), C("W1", "N1", "truoc", 2.5, "cua_so"), C("W2", "HL", "truoc", 17, "cua_so", 1.2),
      C("W3", "HL", "sau", 10, "cua_so", 1.2),
    ],
  };

  it("bản sao đối xứng qua giữa khối kia (chữ L thành chữ U), cửa nối giữ nguyên, cửa sổ bị che thì bỏ", () => {
    const r = only(copyBlock(L, block(L, "N")));
    const d = previewDesign(L, r.ops);
    expect(block(d, r.select).hcn).toEqual({ x: 17, y: 2, rong: 5, sau: 6 });
    expect(r.note).toBe("Đã bỏ cửa sổ W2 vì khối mới che mất.");
    const mine = d.phong.at(-1)!.id;
    expect(d.cua!.filter((c) => c.phong === mine).map((c) => [c.loai, c.canh])).toEqual([
      ["cua_di", "sau"], ["cua_so", "truoc"],
    ]);
  });
  it("cửa khai ở phòng của khối kia cũng có bản sao", () => {
    const d: BanThietKe = { ...L, cua: [C("D1", "HL", "truoc", 2.5), ...L.cua!.slice(1)] };
    const after = previewDesign(d, only(copyBlock(d, block(d, "N"))).ops);
    const door = after.cua!.at(-1)!;
    expect([door.phong, door.canh, door.cach_m]).toEqual([after.phong.at(-1)!.id, "sau", 2.5]);
  });
  it("nhân bản cả nhà thì chép hết các khối liền nhau", () => {
    const d = { ...L, khu_dat: { rong_m: 24, dai_m: 40 } };
    expect(hasWiderHouse(d, block(d, "N"))).toBe(true);
    expect(previewDesign(d, only(copyHouse(d, block(d, "N"))).ops).khoi).toHaveLength(4);
  });
  it("khối đã đối xứng sẵn thì không hỏi quay mặt thế nào", () => {
    expect(copyBlock(L, block(L, "N"))).toHaveProperty("ops");
  });
  it("cửa khai ở phòng của khối kia: bản đối xứng có cửa ở chỗ soi gương", () => {
    const d: BanThietKe = { ...L, cua: [C("D1", "HL", "truoc", 1.5), ...L.cua!.slice(1)] }; // cách mép trái khối N 1,5 m
    const after = previewDesign(d, only(copyBlock(d, block(d, "N")), MIRRORED).ops);
    const door = after.cua!.at(-1)!;
    expect([door.phong, door.canh, door.cach_m]).toEqual([after.phong.at(-1)!.id, "sau", 3.5]);
  });

  describe("trường học mẫu", () => {
    const school = sample("truong-hoc");
    const wing = block(school, "K-B");
    const centre = 2 * block(school, "K-A").hcn.x + block(school, "K-A").hcn.rong; // x soi gương thành centre − x

    it("thành chữ U, giữ nguyên số tầng", () => {
      const r = copyBlock(school, wing);
      expect(labels(r)).toEqual([MIRRORED, SAME]);
      for (const label of [MIRRORED, SAME]) {
        const { ops, select } = only(r, label);
        const { hcn, den_tang } = block(previewDesign(school, ops), select);
        expect([hcn.x, hcn.y, hcn.sau, den_tang]).toEqual([4, wing.hcn.y, wing.hcn.sau, wing.den_tang]);
      }
    });
    it("bản đối xứng có hành lang quay vào sân, mọi phòng là ảnh gương của phòng gốc", () => {
      const { ops, select } = only(copyBlock(school, wing), MIRRORED);
      const d = previewDesign(school, ops);
      const copy = block(d, select);
      const inWing = (design: BanThietKe, h: BanThietKe["khoi"][0]["hcn"]) => design.phong.filter((p) =>
        p.hcn.x >= h.x - 1e-6 && p.hcn.x + p.hcn.rong <= h.x + h.rong + 1e-6 && p.hcn.y + p.hcn.sau <= h.y + h.sau + 1e-6);
      const shape = (rooms: BanThietKe["phong"], flip: boolean) => rooms.map(({ tang, loai, hcn }) =>
        [tang, loai, (flip ? centre - hcn.x - hcn.rong : hcn.x).toFixed(2), hcn.y, hcn.rong, hcn.sau].join(" ")).sort();
      expect(shape(inWing(d, copy.hcn), false)).toEqual(shape(inWing(school, wing.hcn), true));
      const corridor = inWing(d, copy.hcn).find((p) => p.loai === "hanh_lang")!;
      expect(corridor.hcn.x + corridor.hcn.rong).toBeCloseTo(copy.hcn.x + copy.hcn.rong);
    });
  });
});

describe("nhân bản khối xưởng", () => {
  const factory = sample("nha-xuong");
  it("chép xưởng, không chép văn phòng bên trong; chỗ đó thành nền xưởng mở thông", () => {
    const r = only(copyBlock(factory, block(factory, "XB")), SAME);
    const d = previewDesign(factory, r.ops);
    expect(d.khoi.map((k) => k.id)).toEqual(["XA", "XB", "VP", "XB-2"]);
    const { hcn } = block(d, "XB-2");
    const rooms = d.phong.filter((p) => p.hcn.x >= hcn.x && p.hcn.y + p.hcn.sau <= hcn.y + hcn.sau + 1e-6);
    expect(new Set(rooms.map((p) => p.loai))).toEqual(new Set(["xuong"]));
    expect(rooms.reduce((sum, p) => sum + p.hcn.rong * p.hcn.sau, 0)).toBeCloseTo(hcn.rong * hcn.sau);
    expect(r.note).toBe("Bản sao không có văn phòng (khối VP); nền chỗ đó thành nền xưởng. " +
      "Đã bỏ cửa đi CC9 vì khối mới che mất.");
  });
  it("văn phòng trong xưởng thì bảo chọn khối xưởng", () => {
    expect(copyBlock(factory, block(factory, "VP"))).toHaveProperty("error");
  });
});
