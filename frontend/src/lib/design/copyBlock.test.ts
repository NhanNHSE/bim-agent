import { describe, expect, it } from "vitest";
import { copyBlock, copyHouse, hasWiderHouse } from "./copyBlock";
import { previewDesign, type ActionResult, type Choices, type Edit } from "./ops";
import { C, NHA, P, sample } from "./testHouse";
import type { BanThietKe } from "./types";

const only = (r: ActionResult | Choices): Edit => {
  if (!("ops" in r)) throw new Error("error" in r ? r.error : r.question);
  return r;
};
const block = (d: BanThietKe, id: string) => d.khoi.find((k) => k.id === id)!;

describe("nhân bản nhà đứng riêng", () => {
  const roomy: BanThietKe = { ...NHA, khu_dat: { rong_m: 30, dai_m: 12 } };

  it("đặt cách 6 m, chép phòng, cửa, bậc; tên phòng không trùng", () => {
    const r = only(copyBlock(roomy, roomy.khoi[0]));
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
    expect(only(copyBlock(d, d.khoi[0])).note).toBe("Hai nhà chỉ cách nhau 4 m vì khu đất không đủ rộng.");
  });
  it("không đủ đất thì nói thiếu mấy mét", () => {
    expect(copyBlock(NHA, NHA.khoi[0])).toEqual({
      error: "Khu đất không đủ chỗ cho một nhà nữa: cần rộng thêm khoảng 10,2 m, hoặc sâu thêm khoảng 9,2 m. " +
        "Sửa cỡ đất ở mục Khu đất rồi thử lại.",
    });
  });
  it("còn chỗ nhiều phía thì hỏi", () => {
    const d = { ...roomy, khu_dat: { rong_m: 30, dai_m: 30 } };
    const r = copyBlock(d, d.khoi[0]);
    expect("choices" in r && r.choices.map((c) => c.label)).toEqual(["Bên phải, cách 6 m", "Phía sau, cách 6 m"]);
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
  it("trường học mẫu thành chữ U, giữ nguyên số tầng", () => {
    const school = sample("truong-hoc");
    const r = only(copyBlock(school, block(school, "K-B")));
    const d = previewDesign(school, r.ops);
    const [old, copy] = [block(school, "K-B"), block(d, r.select)];
    expect([copy.hcn.y, copy.hcn.sau, copy.den_tang]).toEqual([old.hcn.y, old.hcn.sau, old.den_tang]);
  });
});

describe("nhân bản khối xưởng", () => {
  const factory = sample("nha-xuong");
  it("chép xưởng, không chép văn phòng bên trong; chỗ đó thành nền xưởng mở thông", () => {
    const r = only(copyBlock(factory, block(factory, "XB")));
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
