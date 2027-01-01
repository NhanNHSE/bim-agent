import { describe, expect, it } from "vitest";
import { itemActions, type ItemAction } from "./actions";
import { addSupportColumn } from "./balconies";
import { addDoor, copyDoor } from "./doors";
import { addSteps } from "./steps";
import { idGenerator, type ActionResult } from "./ops";
import { mergeableRooms, mergeRooms, splitRoom } from "./rooms";
import { copyStorey, deleteBlock, deleteStorey } from "./storeys";
import type { BanThietKe, Cua, EditOp, HCN } from "./types";

type Severity = Record<string, unknown> & { id: string };
const DS = [
  "tang",
  "khoi",
  "phong",
  "cua",
  "cot",
  "ban_cong",
  "mai",
  "bac",
  "doc_xe",
  "vach_kinh",
  "lam",
  "cau_truc",
] as const;

/** Bản rút gọn của apply_ops phía máy chủ, đủ cho test. */
function ap(design: BanThietKe, ops: EditOp[]): BanThietKe {
  const d = structuredClone(design) as unknown as Record<string, Severity[]>;
  for (const o of ops) {
    const ds = (d[o.muc] ??= []);
    if (o.lam === "them") {
      if (ds.some((x) => x.id === o.gia_tri.id)) throw new Error(`trùng ${o.gia_tri.id}`);
      ds.push(structuredClone(o.gia_tri) as Severity);
    } else if (o.lam === "thay") d[o.muc] = structuredClone(o.gia_tri) as Severity[];
    else {
      const i = ds.findIndex((x) => x.id === o.id);
      if (i < 0) throw new Error(`không có ${o.muc} ${o.id}`);
      if (o.lam === "xoa") ds.splice(i, 1);
      else Object.assign(ds[i], structuredClone(o.gia_tri));
    }
  }
  return d as unknown as BanThietKe;
}
const lam = (design: BanThietKe, r: ActionResult): BanThietKe => {
  if ("error" in r) throw new Error(r.error);
  return ap(design, r.ops);
};

const NHA: BanThietKe = {
  tieu_de: "Nhà thử",
  khu_dat: { rong_m: 12, dai_m: 14 },
  tang: [
    { id: "T1", ten: "Tầng 1", cao_m: 3.3 },
    { id: "T2", ten: "Tầng 2", cao_m: 3.1 },
  ],
  khoi: [{ id: "A", hcn: { x: 2, y: 3, rong: 8, sau: 6 }, tu_tang: "T1", den_tang: "T2" }],
  phong: [
    { id: "P1", ten: "Phòng khách", tang: "T1", loai: "khach", hcn: { x: 2, y: 3, rong: 5, sau: 6 } },
    { id: "P2", ten: "Phòng ngủ", tang: "T1", loai: "ngu", hcn: { x: 7, y: 3, rong: 3, sau: 6 } },
    { id: "P3", ten: "Phòng ngủ 2", tang: "T2", loai: "ngu", hcn: { x: 2, y: 3, rong: 8, sau: 6 } },
  ],
  cua: [
    { id: "D1", loai: "cua_di", mau: "vom_go", phong: "P1", canh: "truoc", rong_m: 1.6, cao_m: 2.4, cach_m: 1.2 },
    { id: "D2", loai: "cua_di", mau: "go", phong: "P2", canh: "trai", rong_m: 0.9, cao_m: 2.2, cach_m: 1.5 },
    { id: "W1", loai: "cua_so", mau: "vom", phong: "P1", canh: "sau", rong_m: 1.2, cao_m: 1.8, cach_m: 4 },
  ],
  ban_cong: [{ id: "BC1", ten: "Ban công", tang: "T2", hcn: { x: 4, y: 1.8, rong: 4, sau: 1.2 } }],
  mai: [{ id: "M1", hcn: { x: 2, y: 3, rong: 8, sau: 6 }, tren_tang: "T2" }],
};
const phong = (design: BanThietKe, id: string) => design.phong.find((p) => p.id === id)!;
const cua = (design: BanThietKe, id: string) => design.cua!.find((c) => c.id === id)!;

describe("thêm, nhân bản cửa", () => {
  it("cửa sổ mới lấy kiểu cửa sổ trong nhà, đặt giữa đoạn tường ngoài trống dài nhất", () => {
    const r = addDoor(NHA, phong(NHA, "P2"), "cua_so");
    const c = cua(lam(NHA, r), "W2");
    expect(c).toMatchObject({
      loai: "cua_so",
      mau: "vom",
      phong: "P2",
      canh: "phai",
      cach_m: 3,
      rong_m: 1.2,
      cao_m: 1.8,
    });
    expect(r).toMatchObject({ select: "W2" });
  });
  it("cửa đi mới nối sang phòng bên, không đè cửa đang có trên tường đó", () => {
    const c = cua(lam(NHA, addDoor(NHA, phong(NHA, "P1"), "cua_di")), "D3");
    expect(c).toMatchObject({ mau: "go", canh: "phai", rong_m: 0.9 });
    expect(Math.abs(c.cach_m! - 1.5)).toBeGreaterThan(0.9);
  });
  it("tầng trên: cửa đi ra ngoài chỉ đặt chỗ có ban công; không có thì nói rõ", () => {
    const r = addDoor(NHA, phong(NHA, "P3"), "cua_di");
    expect(r).toEqual({ error: "Phòng này không còn đoạn tường nào đủ chỗ cho cửa đi." });
    const ra = { ...cua(NHA, "D2"), id: "D9", phong: "P3", canh: "truoc", cach_m: 3 };
    const c = cua(lam({ ...NHA, cua: [...NHA.cua!, ra] }, copyDoor({ ...NHA, cua: [...NHA.cua!, ra] }, ra)), "D10");
    expect(2 + c.cach_m! - 0.45).toBeGreaterThanOrEqual(4); // trong bề rộng ban công x = 4…8
    expect(2 + c.cach_m! + 0.45).toBeLessThanOrEqual(8);
  });
  it("tầng thấp thì cửa sổ mới thấp lại, tầng hầm thì không có cửa sổ", () => {
    const thap: BanThietKe = { ...NHA, tang: [NHA.tang[0], { ...NHA.tang[1], cao_m: 2.6 }] };
    expect(cua(lam(thap, addDoor(thap, phong(thap, "P3"), "cua_so")), "W2").cao_m).toBe(1.1);
    const ham: BanThietKe = { ...NHA, tang: [{ ...NHA.tang[0], ham: true }, NHA.tang[1]] };
    expect(addDoor(ham, phong(ham, "P2"), "cua_so")).toHaveProperty("error");
  });
  it("bậc trước cửa áp sát nhà, giữa cửa, có rồi thì không thêm nữa", () => {
    const design = lam(NHA, addSteps(NHA, cua(NHA, "D1")));
    expect(design.bac![0]).toMatchObject({ huong_xuong: "truoc", hcn: { x: 2.1, y: 2.1, rong: 2.2, sau: 0.9 } });
    expect(addSteps(design, cua(design, "D1"))).toEqual({ error: "Trước cửa này đã có bậc tam cấp." });
  });
});

describe("chia, gộp phòng", () => {
  it("chia đôi theo cạnh dài: hai nửa lát kín chỗ cũ, cửa theo nửa chứa nó, có cửa thông nhau", () => {
    const design = lam(NHA, splitRoom(NHA, phong(NHA, "P1")));
    expect(phong(design, "P1").hcn).toEqual({ x: 2, y: 3, rong: 5, sau: 3 });
    expect(phong(design, "P4")).toMatchObject({
      ten: "Phòng khách 2",
      loai: "khach",
      hcn: { x: 2, y: 6, rong: 5, sau: 3 },
    });
    expect(cua(design, "D1").phong).toBe("P1");
    expect(cua(design, "W1")).toMatchObject({ phong: "P4", cach_m: 4 });
    expect(cua(design, "D3")).toMatchObject({ loai: "cua_di", phong: "P4", canh: "truoc" });
  });
  it("tường mới né cửa của phòng bên trên cùng bức tường", () => {
    const design: BanThietKe = {
      ...NHA,
      cua: [{ ...cua(NHA, "D2"), cach_m: 3 }],
    }; // D2 khai ở P2, nằm giữa tường P1–P2
    const h = phong(lam(design, splitRoom(design, phong(design, "P1"))), "P1").hcn;
    expect(Math.abs(h.sau - 3)).toBeGreaterThanOrEqual(0.55);
  });
  it("phòng đang mở thông: nửa mới còn giáp phòng kia thì vẫn thông", () => {
    const design = structuredClone(NHA);
    design.phong[0].mo_thong = ["P2"];
    design.phong[1].mo_thong = ["P1"];
    design.cua = [];
    const s = lam(design, splitRoom(design, design.phong[0]));
    expect(phong(s, "P1").mo_thong).toEqual(["P2"]);
    expect(phong(s, "P4").mo_thong).toEqual(["P2"]);
    expect(phong(s, "P2").mo_thong).toEqual(["P1", "P4"]);
  });
  it("gộp là phép ngược của chia: phòng về chỗ cũ, cửa về vị trí cũ", () => {
    const chia = lam(NHA, splitRoom(NHA, phong(NHA, "P1")));
    expect(mergeableRooms(chia, phong(chia, "P4")).map((p) => p.id)).toEqual(["P1"]);
    const design = lam(chia, mergeRooms(chia, phong(chia, "P4"), phong(chia, "P1")));
    expect(design.phong).toEqual(NHA.phong);
    expect(design.cua!.map((c) => c.id)).toEqual(["D1", "D2", "W1"]);
    expect(cua(design, "W1")).toMatchObject({ phong: "P1", canh: "sau", cach_m: 4 });
  });
  it("gộp phòng: cửa ở tường giữa bỏ đi, cửa đặt giữa cạnh giữ nguyên chỗ thật", () => {
    const w: Cua = { id: "W5", loai: "cua_so", mau: "vom", phong: "P2", canh: "sau", rong_m: 1, cao_m: 1.4 };
    const bt0: BanThietKe = { ...NHA, cua: [...NHA.cua!, w] };
    const design = lam(bt0, mergeRooms(bt0, phong(bt0, "P2"), phong(bt0, "P1")));
    expect(design.cua!.some((c) => c.id === "D2")).toBe(false);
    expect(cua(design, "W5")).toMatchObject({ phong: "P1", cach_m: 6.5 }); // x = 8,5 như cũ
    expect(phong(design, "P1").hcn).toEqual({ x: 2, y: 3, rong: 8, sau: 6 });
  });
  it("cầu thang không chia, phòng quá nhỏ không chia", () => {
    expect(splitRoom(NHA, { ...phong(NHA, "P1"), loai: "thang" })).toHaveProperty("error");
    expect(splitRoom(NHA, { ...phong(NHA, "P1"), hcn: { x: 2, y: 3, rong: 2, sau: 2 } })).toHaveProperty("error");
  });
});

describe("tầng, khối, cột", () => {
  it("thêm tầng giống tầng 2: khối và mái nâng theo, phòng và ban công có mã riêng", () => {
    const design = lam(NHA, copyStorey(NHA, "T2"));
    expect(design.tang.map((t) => [t.id, t.ten])).toEqual([["T1", "Tầng 1"], ["T2", "Tầng 2"], ["T3", "Tầng 3"]]);
    expect(design.khoi[0].den_tang).toBe("T3");
    expect(design.mai![0].tren_tang).toBe("T3");
    expect(design.phong.at(-1)).toMatchObject({ id: "P4", tang: "T3", hcn: phong(NHA, "P3").hcn });
    expect(design.ban_cong!.at(-1)).toMatchObject({ id: "BC2", tang: "T3" });
  });
  it("thêm tầng giống tầng 1: xen vào giữa, không chép cửa ra sân", () => {
    const design = lam(NHA, copyStorey(NHA, "T1"));
    expect(design.tang.map((t) => t.id)).toEqual(["T1", "T3", "T2"]);
    expect(design.cua!.filter((c) => phong(design, c.phong).tang === "T3").map((c) => c.loai).sort()).toEqual([
      "cua_di",
      "cua_so",
    ]);
  });
  it("thêm tầng rồi xoá tầng đó thì về như cũ", () => {
    const design = lam(NHA, copyStorey(NHA, "T2"));
    expect(lam(design, deleteStorey(design, "T3"))).toEqual(NHA);
  });
  it("không xoá được tầng mẫu còn tầng theo, tầng cuối cùng, khối cuối cùng", () => {
    const mau: BanThietKe = { ...NHA, tang: [...NHA.tang, { id: "T3", ten: "Tầng 3", cao_m: 3.1, giong_tang: "T2" }] };
    expect(deleteStorey(mau, "T2")).toEqual({
      error: "Tầng 3 đang lấy phòng theo tầng này nên chưa xoá được. Xoá các tầng đó trước.",
    });
    expect(deleteStorey({ ...NHA, tang: [NHA.tang[0]] }, "T1")).toHaveProperty("error");
    expect(deleteBlock(NHA, NHA.khoi[0])).toHaveProperty("error");
  });
  it("cột đỡ ban công đứng ở hai góc ngoài, tầng 3 thì nối xuống tới đất", () => {
    let design = lam(NHA, addSupportColumn(NHA, NHA.ban_cong![0]));
    design = lam(design, addSupportColumn(design, NHA.ban_cong![0]));
    expect(design.cot!.map((c) => [c.tang, c.x, c.y])).toEqual([["T1", 4.2, 2], ["T1", 7.8, 2]]);
    expect(addSupportColumn(design, NHA.ban_cong![0])).toHaveProperty("error");
    const cao = lam(NHA, copyStorey(NHA, "T2"));
    expect(lam(cao, addSupportColumn(cao, cao.ban_cong![1])).cot!.map((c) => c.tang)).toEqual(["T2", "T1"]);
  });
  it("mã mới tăng số cuối, giữ số chữ số, không trùng mục khác loại", () => {
    const ma = idGenerator({ ...NHA, cua: [...NHA.cua!, { ...cua(NHA, "W1"), id: "W-09" }] });
    expect([ma("W-07"), ma("W-08"), ma("P1"), ma("SAN")]).toEqual(["W-08", "W-10", "P4", "SAN-2"]);
  });
});

/** Kết quả của một nút; nút hỏi chọn cách thì kết quả của từng cách. */
function cachLam(id: string, h: ItemAction): [string, ItemAction, ActionResult][] {
  const r = h.run();
  if (!("choices" in r)) return [[`${id}: ${h.label}`, h, r]];
  expect(r.choices.length, h.label).toBeGreaterThan(1);
  return r.choices.map((c) => [`${id}: ${h.label}, ${c.label}`, h, c.run()]);
}

describe("mọi nút của mọi mục trên 6 căn mẫu", () => {
  const can = import.meta.glob<BanThietKe>("../../../../designs/*-mau.json", { eager: true, import: "default" });
  const dt = (ds: HCN[]) => ds.reduce((a, h) => a + h.rong * h.sau, 0);
  it.each(["biet-thu", "chung-cu", "van-phong", "truong-hoc", "chua", "nha-xuong"])("%s", (ten) => {
    const design = can[`../../../../designs/${ten}-mau.json`];
    const goc = JSON.stringify(design);
    let dem = 0;
    for (const muc of DS)
      for (const { id } of (design[muc] ?? []) as Severity[])
        for (const [o, h, r] of itemActions(design, id).flatMap((x) => cachLam(id, x))) {
          if ("error" in r) {
            expect(r.error, o).toMatch(/\.$/);
            continue;
          }
          const s = ap(design, r.ops);
          dem++;
          const ids = DS.flatMap((m) => ((s[m] ?? []) as Severity[]).map((x) => x.id));
          expect(new Set(ids).size, o).toBe(ids.length);
          expect(ids.concat("_khu_dat"), o).toContain(r.select);
          for (const x of ids) expect(x, o).toMatch(/^[A-Za-z0-9][A-Za-z0-9_-]{0,39}$/);
          // không còn chỗ nào trỏ tới mục đã xoá
          const co = new Set(ids);
          const tro = [
            ...s.phong.flatMap((p) => [p.tang, ...(p.mo_thong ?? [])]),
            ...(s.cua ?? []).map((c) => c.phong),
            ...[...(s.cot ?? []), ...(s.ban_cong ?? [])].map((c) => c.tang),
            ...s.khoi.flatMap((k) => [k.tu_tang, k.den_tang]),
            ...(s.mai ?? []).map((m) => m.tren_tang),
            ...[...(s.vach_kinh ?? []), ...(s.lam ?? [])].flatMap((v) =>
              [v.khoi, v.tu_tang ?? v.khoi, v.den_tang ?? v.khoi]),
            ...(s.cau_truc ?? []).map((c) => c.khoi),
            ...s.tang.flatMap((t) => (t.giong_tang ? [t.giong_tang] : [])),
          ];
          for (const x of tro) expect(co.has(x), `${o} → ${x}`).toBe(true);
          if (h.label === "Chia đôi phòng" || h.label.startsWith("Gộp"))
            expect(dt(s.phong.map((p) => p.hcn)), o).toBeCloseTo(dt(design.phong.map((p) => p.hcn)), 6);
        }
    expect(dem).toBeGreaterThan(20);
    expect(JSON.stringify(design)).toBe(goc); // hàm thuần: không đụng vào bản đang xem
  });
});
