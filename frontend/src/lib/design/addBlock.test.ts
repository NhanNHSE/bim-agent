import { describe, expect, it } from "vitest";
import { addBlock } from "./addBlock";
import { columnLines } from "./columnLines";
import { emptyFloor } from "./emptyFloor";
import { addRoomInGap, roomGaps } from "./newRooms";
import { previewDesign, type ActionResult, type Choices, type Edit } from "./ops";
import { NHA, sample } from "./testHouse";
import type { BanThietKe } from "./types";

const labels = (r: ActionResult | Choices) => ("choices" in r ? r.choices.map((c) => c.label) : []);
const pick = (r: ActionResult | Choices, start: string): Edit => {
  const choice = "choices" in r ? r.choices.find((c) => c.label.startsWith(start))! : null;
  const out = choice ? choice.run() : r;
  if (!("ops" in out)) throw new Error("error" in out ? out.error : start);
  return out;
};
/** Khu đất rộng thêm 20 m bên phải và phía sau. */
const roomy: BanThietKe = { ...NHA, khu_dat: { rong_m: 34, dai_m: 32 } };

describe("thêm khối bên cạnh", () => {
  it("hỏi phía và số tầng, phía không đủ đất thì không hỏi", () => {
    // trước nhà còn 2 m, trừ phào thì không đủ; bên trái còn 1 m
    expect(labels(addBlock(roomy, roomy.khoi[0]))).toEqual([
      "Phía sau, 1 tầng (6,7 × 4 m)", "Phía sau, 2 tầng (6,7 × 4 m)",
      "Bên phải, 1 tầng (4 × 8 m)", "Bên phải, 2 tầng (4 × 8 m)",
    ]);
    expect(addBlock({ ...NHA, khu_dat: { rong_m: 12, dai_m: 11 } }, NHA.khoi[0])).toEqual({
      error: "Quanh khối này không còn chỗ cho một khối nữa: cần khoảng đất trống sâu ít nhất 2 m tính cả mái vươn.",
    });
  });
  it("mỗi tầng một phòng, có cửa sang nhà và cửa sổ ra ngoài", () => {
    const r = pick(addBlock(roomy, roomy.khoi[0]), "Bên phải, 2");
    const d = previewDesign(roomy, r.ops);
    const rooms = d.phong.filter((p) => p.ten.startsWith("Phòng mới"));
    expect(rooms.map((p) => [p.tang, p.hcn])).toEqual(
      ["T1", "T2"].map((t) => [t, { x: 11, y: 2, rong: 4, sau: 8 }]));
    for (const p of rooms) {
      const doors = d.cua!.filter((c) => c.phong === p.id);
      expect(doors.filter((c) => c.loai === "cua_di").map((c) => c.canh)).toEqual(["trai"]);
      expect(doors.filter((c) => c.loai === "cua_so")).toHaveLength(2);
    }
    expect(r.select).toBe(rooms[0].id);
  });
  it("hai đầu khối mới trùng hàng cột của nhà", () => {
    const school = sample("truong-hoc");
    const host = school.khoi[0];
    const choices = addBlock(school, host);
    const d = previewDesign(school, pick(choices, "Phía trước").ops);
    const { x, rong } = d.khoi.at(-1)!.hcn;
    expect(columnLines(school, host, "x")).toEqual(expect.arrayContaining([x, x + rong]));
  });
  it("khối thấp hơn nhà không áp vào buồng thang", () => {
    const factory = sample("nha-xuong");
    const d = previewDesign(factory, pick(addBlock(factory, factory.khoi.find((k) => k.id === "VP")!), "Bên trái, 1").ops);
    const { y, sau } = d.khoi.at(-1)!.hcn;
    const well = factory.phong.find((p) => p.id === "P-TH1")!.hcn; // chừa chỗ này dù phải che một cửa sổ văn phòng
    expect(y + sau <= well.y || y >= well.y + well.sau).toBe(true);
  });
  it("bỏ cửa sổ bị che, trổ cửa sổ khác cho phòng mất hết cửa sổ, mã cũ không dùng lại", () => {
    const d: BanThietKe = {
      ...roomy,
      cua: [...NHA.cua!.filter((c) => c.id !== "W3"), { ...NHA.cua![3], id: "W3", phong: "C", canh: "phai", cach_m: 2 }],
    };
    const r = pick(addBlock(d, d.khoi[0]), "Bên phải, 1");
    expect(r.note).toBe("Đã bỏ cửa sổ W3 vì khối mới che mất, trổ cửa sổ khác cho phòng C.");
    const after = previewDesign(d, r.ops);
    expect(after.cua!.some((c) => c.id === "W3")).toBe(false);
    expect(after.cua!.filter((c) => c.phong === "C" && c.loai === "cua_so").map((c) => c.canh)).toEqual(["sau"]);
  });
  it("không đặt khối lấp một nửa cửa ra sân", () => {
    const d: BanThietKe = { ...roomy, cua: [...NHA.cua!, { ...NHA.cua![0], id: "D9", phong: "B", canh: "phai", cach_m: 2 }] };
    const after = previewDesign(d, pick(addBlock(d, d.khoi[0]), "Bên phải, 1").ops);
    const { y, sau } = after.khoi.at(-1)!.hcn;
    expect(y >= 4.45 + 0.35 || (y <= 3.55 - 0.35 && y + sau >= 4.45 + 0.35)).toBe(true);
  });
  it("khối trên mái hay dưới đất thì chỉ sang khối khác", () => {
    const office = sample("van-phong");
    const top = office.khoi.find((k) => k.id === "K8")!;
    expect(addBlock(office, top)).toEqual({
      error: "Khối này đứng trên tầng 7, không đứng trên đất. Chọn khối bên dưới.",
    });
  });
});

describe("chỗ sàn trống", () => {
  const without = (...ids: string[]): BanThietKe => ({ ...NHA, phong: NHA.phong.filter((p) => !ids.includes(p.id)) });

  it("gom thành hình chữ nhật lớn nhất, bỏ khe hẹp do vẽ lệch", () => {
    expect(emptyFloor(NHA, "T1")).toEqual([]);
    expect(emptyFloor(without("B", "C"), "T1")).toEqual([{ x: 6, y: 2, rong: 5, sau: 8 }]);
    // bỏ A và C: chỗ trống hình chữ L chia thành hai hình
    expect(emptyFloor(without("A", "C"), "T1")).toEqual([
      { x: 1, y: 2, rong: 5, sau: 8 }, { x: 6, y: 6, rong: 5, sau: 4 },
    ]);
    const gap: BanThietKe = { ...NHA, phong: NHA.phong.map((p) => (p.id === "A" ? { ...p, hcn: { ...p.hcn, rong: 4.8 } } : p)) };
    expect(emptyFloor(gap, "T1")).toEqual([]);
  });
  it("thêm phòng vào chỗ trống, có cửa đi và cửa sổ", () => {
    const d = without("C");
    expect(roomGaps(d, "T1")).toHaveLength(1);
    const r = addRoomInGap({ ...d, cua: d.cua!.filter((c) => c.phong !== "C") }, "T1") as Edit;
    const added = r.ops.filter((o) => o.lam === "them").map((o) => [o.muc, o.gia_tri.loai, o.gia_tri.canh]);
    expect(added).toEqual([["phong", "khac", undefined], ["cua", "cua_di", "truoc"], ["cua", "cua_so", "sau"]]);
  });
  it("không còn chỗ trống thì báo", () => {
    expect(addRoomInGap(NHA, "T1")).toEqual({ error: "Tầng này không còn chỗ trống nào đủ làm phòng." });
  });
});
