import { describe, expect, it } from "vitest";
import {
  boBanSao,
  cayThietKe,
  cuaCungKieu,
  docSo,
  docTruong,
  kiemSo,
  mucTuCauKien,
  opSua,
  timChon,
  toTien,
  viTri,
  type BanThietKe,
  type KhuonMau,
  type Truong,
} from "./thiet-ke";

// bảng nhãn rút gọn, cùng dạng /api/khuon-mau (máy chủ là nơi duy nhất khai nhãn)
const KH: KhuonMau = {
  muc: {
    phong: {
      nhan: "Phòng",
      truong: [
        {
          khoa: "loai",
          nhan: "Công năng",
          kieu: "chon",
          lua_chon: [
            ["khach", "Phòng khách"],
            ["ngu", "Phòng ngủ"],
          ],
        },
      ],
    },
    cua: {
      nhan: "Cửa",
      truong: [
        {
          khoa: "canh",
          nhan: "Nằm ở cạnh",
          kieu: "chon",
          lua_chon: [
            ["truoc", "Phía trước (giáp đường)"],
            ["trai", "Bên trái"],
          ],
        },
      ],
    },
  },
  phong_cach: { goi: [["tan_co_dien", "Tân cổ điển"]], vai_tro: {}, nhan_vai_tro: {}, vat_lieu: [] },
  ten_loai_cua: { cua_so: "Cửa sổ", cua_di: "Cửa đi" },
  ten_kieu_mai: { chop: "Mái chóp", bang: "Mái bằng" },
};

const BT: BanThietKe = {
  tieu_de: "Nhà thử",
  khu_dat: { rong_m: 12, dai_m: 14 },
  tang: [
    { id: "T1", ten: "Tầng 1", cao_m: 3.3 },
    { id: "T2", ten: "Tầng 2", cao_m: 3.1 },
  ],
  khoi: [{ id: "A", hcn: { x: 2, y: 2, rong: 8, sau: 6 }, tu_tang: "T1", den_tang: "T2" }],
  phong: [
    { id: "P1", ten: "Phòng khách", tang: "T1", loai: "khach", hcn: { x: 2, y: 2, rong: 4.5, sau: 6 } },
    { id: "P2", ten: "Phòng ngủ", tang: "T1", loai: "ngu", hcn: { x: 6.5, y: 2, rong: 3.5, sau: 6 } },
    { id: "P3", ten: "Phòng ngủ 2", tang: "T2", loai: "ngu", hcn: { x: 2, y: 2, rong: 8, sau: 6 } },
  ],
  cua: [
    { id: "D1", loai: "cua_di", mau: "go", phong: "P1", canh: "truoc", rong_m: 1.6, cao_m: 2.4 },
    { id: "W1", loai: "cua_so", mau: "vom", phong: "P2", canh: "truoc", rong_m: 1.2, cao_m: 1.8 },
    { id: "W2", loai: "cua_so", mau: "vom", phong: "P1", canh: "trai", rong_m: 1.2, cao_m: 1.8 },
    { id: "W3", loai: "cua_so", mau: "vom", phong: "P3", canh: "truoc", rong_m: 1.2, cao_m: 1.8 },
    { id: "W4", loai: "cua_so", mau: "vom", phong: "P2", canh: "sau", rong_m: 1.0, cao_m: 1.8 },
  ],
  ban_cong: [{ id: "BC1", ten: "Ban công", tang: "T2", hcn: { x: 3, y: 0.8, rong: 4, sau: 1.2 } }],
  mai: [{ id: "M1", hcn: { x: 2, y: 2, rong: 8, sau: 6 }, tren_tang: "T2", doc_deg: 30 }],
  cot: [{ id: "C1", x: 3.2, y: 1, tang: "T1" }],
  bac: [{ id: "B1", hcn: { x: 3, y: 0.5, rong: 2, sau: 0.9 }, huong_xuong: "truoc" }],
  gia_dinh: ["Cao tầng 3,3 m", "Mái ngói"],
};

const nhan = (ns: ReturnType<typeof cayThietKe>): string[] => ns.map((n) => `${n.nhan}|${n.phu ?? ""}`);

describe("cây bản thiết kế", () => {
  const cay = cayThietKe(BT, KH);
  it("theo thứ tự khu đất, khối, tầng, mái, bậc rồi các mục chung", () => {
    expect(nhan(cay)).toEqual([
      "Khu đất|12 × 14 m",
      "Khối A|8 × 6 m · tầng 1–2",
      "Tầng 1|3,3 m · 2 phòng",
      "Tầng 2|3,1 m · 1 phòng",
      "Mái chóp M1|dốc 30° · trên tầng 2",
      "Bậc tam cấp B1|2 × 0,9 m",
      "Kết cấu sơ bộ|khung bê tông cốt thép",
      "Phong cách|tân cổ điển",
      "Điều agent tự quyết|2",
      "Bảng đơn giá|",
    ]);
  });
  it("tầng chứa phòng (phòng chứa cửa), ban công và cột của tầng", () => {
    const t1 = cay.find((n) => n.khoa === "T1")!;
    expect(nhan(t1.con!)).toEqual(["Phòng khách|27 m²", "Phòng ngủ|21 m²", "Cột C1|Ø 0,32 m"]);
    expect(nhan(t1.con![0].con!)).toEqual(["Cửa đi D1|1,6 × 2,4 m", "Cửa sổ W2|1,2 × 1,8 m"]);
    expect(nhan(cay.find((n) => n.khoa === "T2")!.con!)).toEqual(["Phòng ngủ 2|48 m²", "Ban công|4 × 1,2 m"]);
    expect(cay.find((n) => n.khoa === "_don_gia")!.lienKet).toBe("khoi-luong");
  });
  it("chùa: khối chia gian, mái cong chồng diêm, cột gỗ, khung gỗ theo gói phong cách", () => {
    const bt: BanThietKe = {
      ...BT,
      phong_cach: { goi: "truyen_thong_bac_bo" },
      khoi: [{ ...BT.khoi[0], nhip_x_m: [2.4, 3.2, 2.4], nhip_y_m: [6] }],
      mai: [{ id: "M1", kieu: "cong", hcn: BT.khoi[0].hcn, tren_tang: "T2", doc_deg: 36, chong_diem: true }],
      cot: [{ id: "C1", x: 3.2, y: 1, tang: "T1", mau: "go", duong_kinh_m: 0.36 }],
    };
    const kh: KhuonMau = {
      ...KH,
      phong_cach: { ...KH.phong_cach, goi: [["truyen_thong_bac_bo", "Truyền thống Bắc Bộ"]], khung: { truyen_thong_bac_bo: "go" } },
      ten_kieu_mai: { ...KH.ten_kieu_mai, cong: "Mái cong đầu đao" },
    };
    const c = nhan(cayThietKe(bt, kh));
    expect(c).toContain("Khối A|8 × 6 m · 3 gian · tầng 1–2");
    expect(c).toContain("Mái cong đầu đao M1|dốc 36° · chồng diêm · trên tầng 2");
    expect(c).toContain("Kết cấu sơ bộ|khung gỗ, cột tròn kê chân tảng");
    expect(c).toContain("Phong cách|truyền thống Bắc Bộ");
    const t1 = cayThietKe(bt, kh).find((n) => n.khoa === "T1")!;
    expect(nhan(t1.con!)).toContain("Cột C1|Ø 0,36 m · gỗ");
  });
  it("nhà xưởng: khối thông tầng, mái tôn có cửa trời, cầu trục, khung thép", () => {
    const bt: BanThietKe = {
      ...BT,
      phong_cach: { goi: "cong_nghiep" },
      khoi: [{ ...BT.khoi[0], thong_tang: true, nhip_x_m: [4, 4], nhip_y_m: [3, 3] }],
      mai: [{ id: "M1", kieu: "ton", hcn: BT.khoi[0].hcn, tren_tang: "T2", doc_deg: 5.71, cua_troi: true }],
      cau_truc: [{ id: "CT1", khoi: "A", nhip: 2, tai_trong_t: 10, cao_ray_m: 6.5 }],
    };
    const kh: KhuonMau = {
      ...KH,
      phong_cach: { ...KH.phong_cach, goi: [["cong_nghiep", "Công nghiệp"]], khung: { cong_nghiep: "thep" } },
      ten_kieu_mai: { ...KH.ten_kieu_mai, ton: "Mái tôn dốc thấp" },
    };
    const c = nhan(cayThietKe(bt, kh));
    expect(c).toContain("Khối A|8 × 6 m · thông tầng · tầng 1–2");
    expect(c).toContain("Mái tôn dốc thấp M1|dốc 5,7° · cửa trời · trên tầng 2");
    expect(c).toContain("Cầu trục CT1|10 tấn · khối A · nhịp 2");
    expect(c).toContain("Kết cấu sơ bộ|khung thép tiền chế, cột kèo chữ I");
    expect(timChon("CT1", bt)).toMatchObject({ muc: "cau_truc", it: { id: "CT1" } });
    expect(viTri("CT1", bt, kh)).toBe("Chạy dọc khối A · nhịp 2 · ray cao 6,5 m");
    // bấm trong hình 3D: kèo, xà gồ, tôn đầu hồi, cột cửa trời về mái; dầm ray, vai cột về cầu trục
    expect(mucTuCauKien("M1-KEO03", bt)).toBe("M1");
    expect(mucTuCauKien("M1-XG012", bt)).toBe("M1");
    expect(mucTuCauKien("M1-HOI2", bt)).toBe("M1");
    expect(mucTuCauKien("M1-CT004", bt)).toBe("M1");
    expect(mucTuCauKien("CT1", bt)).toBe("CT1");
    expect(mucTuCauKien("CT1-DR03", bt)).toBe("CT1");
    expect(mucTuCauKien("CT1-VC11", bt)).toBe("CT1");
    expect(mucTuCauKien("T1-OT02", bt)).toBe("T1"); // tôn ốp tường về tầng như tường
    expect(mucTuCauKien("XGT014", bt)).toBe("_ket_cau"); // xà gồ tường thuộc khung
  });
  it("nhiều khối thì gom vào một nhóm", () => {
    const bt = { ...BT, khoi: [...BT.khoi, { ...BT.khoi[0], id: "B" }] };
    const g = cayThietKe(bt, KH).find((n) => n.khoa === "_khoi")!;
    expect(g.nhan).toBe("Khối nhà");
    expect(g.phu).toBe("2 khối");
    expect(g.con!.map((n) => n.khoa)).toEqual(["A", "B"]);
  });
  it("mở sẵn các nhánh chứa mục đang chọn", () => {
    expect(toTien("W2", BT)).toEqual(["T1", "P1"]);
    expect(toTien("BC1", BT)).toEqual(["T2"]);
    expect(toTien("T1", BT)).toEqual([]);
  });
  it("tìm mục đang chọn và vị trí của nó", () => {
    expect(timChon("W2", BT)).toMatchObject({ muc: "cua", it: { id: "W2" } });
    expect(timChon("_khu_dat", BT)).toMatchObject({ muc: "khu_dat", it: BT.khu_dat });
    expect(timChon("XX", BT)).toBeNull();
    expect(viTri("W2", BT, KH)).toBe("Tầng 1 · Phòng khách · cạnh bên trái");
    expect(viTri("P2", BT, KH)).toBe("Tầng 1 · phòng ngủ · 21 m²");
  });
});

describe("cấu kiện bấm trong hình 3D → mục để sửa", () => {
  it("cửa, phòng, mái là chính nó; phào và lan can về mục sinh ra nó; tường và sàn về tầng", () => {
    expect(mucTuCauKien("W1", BT)).toBe("W1");
    expect(mucTuCauKien("CHI-W1", BT)).toBe("W1");
    expect(mucTuCauKien("BC1-LC", BT)).toBe("BC1");
    expect(mucTuCauKien("CT-P2", BT)).toBe("P2");
    expect(mucTuCauKien("T2-TN03", BT)).toBe("T2");
    expect(mucTuCauKien("SAN-T2-0", BT)).toBe("T2");
    expect(mucTuCauKien("NEN-0", BT)).toBe("T1");
    expect(mucTuCauKien("D-T2-01", BT)).toBe("_ket_cau");
    expect(mucTuCauKien("C-03-T1", BT)).toBe("_ket_cau");
    expect(mucTuCauKien("la", BT)).toBeNull();
  });
  it("bản sao ở tầng điển hình (<id>~<tầng>) về mục gốc ở tầng mẫu", () => {
    const bt: BanThietKe = { ...BT, tang: [...BT.tang, { id: "T10", ten: "Tầng 10", cao_m: 3.1, giong_tang: "T2" }] };
    expect(boBanSao("P3~T10", bt)).toBe("P3");
    expect(boBanSao("BC1~T10-LC", bt)).toBe("BC1-LC");
    expect(boBanSao("CHI-W1~T10", bt)).toBe("CHI-W1");
    expect(boBanSao("P3~T1x", bt)).toBe("P3~T1x"); // không phải tầng nào: giữ nguyên
    expect(mucTuCauKien("P3~T10", bt)).toBe("P3");
    expect(mucTuCauKien("BC1~T10-LC", bt)).toBe("BC1");
    expect(mucTuCauKien("CHI-W1~T10", bt)).toBe("W1");
    expect(nhan(cayThietKe(bt, KH))).toContain("Tầng 10|3,1 m · giống tầng 2");
  });
});

describe("ô nhập số", () => {
  const rong: Truong = { khoa: "rong_m", nhan: "Rộng", kieu: "so", don_vi: "m", lon_hon: 0.3, toi_da: 6 };
  it("đọc dấu phẩy hay dấu chấm, ô trống là null", () => {
    expect(docSo("1,6")).toBe(1.6);
    expect(docSo(" 2.25 ")).toBe(2.25);
    expect(docSo("-0,45")).toBe(-0.45);
    expect(docSo("")).toBeNull();
    expect(docSo("rộng")).toBeUndefined();
    expect(docSo("1,2,3")).toBeUndefined();
  });
  it("báo vượt giới hạn bằng lời", () => {
    expect(kiemSo(1.2, rong)).toBeNull();
    expect(kiemSo(0.3, rong)).toBe("Phải lớn hơn 0,3 m");
    expect(kiemSo(6.5, rong)).toBe("Tối đa 6 m");
    expect(kiemSo(-1, { ...rong, lon_hon: undefined, toi_thieu: -1.5 })).toBeNull();
  });
});

describe("thao tác sửa gửi máy chủ", () => {
  it("đọc và ghi trường lồng", () => {
    expect(docTruong(BT.phong[0], "hcn.rong")).toBe(4.5);
    expect(opSua("phong", "P1", "hcn.rong", 5)).toEqual({ lam: "sua", muc: "phong", id: "P1", gia_tri: { hcn: { rong: 5 } } });
    expect(opSua("cua", "D1", "cach_m", null)).toEqual({ lam: "sua", muc: "cua", id: "D1", gia_tri: { cach_m: null } });
    expect(opSua("khu_dat", undefined, "rong_m", 13)).toEqual({ lam: "sua", muc: "khu_dat", gia_tri: { rong_m: 13 } });
    expect(opSua("phong_cach", undefined, "vat_lieu.mai", "go_nau")).toEqual({
      lam: "sua",
      muc: "phong_cach",
      gia_tri: { vat_lieu: { mai: "go_nau" } },
    });
  });
  it("cửa cùng kiểu: cùng loại, mẫu, rộng, cao, cùng tầng", () => {
    expect(cuaCungKieu(BT, BT.cua![1]).map((c) => c.id)).toEqual(["W2"]);
    expect(cuaCungKieu(BT, BT.cua![0])).toEqual([]);
  });
});

describe("chung cư: tầng hầm, mái bằng, dốc xe", () => {
  const bt: BanThietKe = {
    ...BT,
    tang: [{ id: "H1", ten: "Tầng hầm", cao_m: 3.3, ham: true }, ...BT.tang],
    khoi: [{ id: "KH", hcn: { x: 2, y: 2, rong: 8, sau: 6 }, tu_tang: "H1", den_tang: "H1" }, ...BT.khoi],
    mai: [{ id: "MB", kieu: "bang", hcn: { x: 2, y: 2, rong: 8, sau: 6 }, tren_tang: "T2", tuong_chan_m: 1.1 }],
    doc_xe: [{ id: "DX", hcn: { x: 10, y: 2, rong: 3.6, sau: 19 }, huong_xuong: "sau", tang: "H1" }],
  };
  const cay = cayThietKe(bt, KH);
  it("tầng trên mặt đất vẫn đánh số từ tầng 1, tầng hầm gọi theo tên", () => {
    expect(nhan(cay.find((n) => n.khoa === "_khoi")!.con!)).toEqual([
      "Khối KH|8 × 6 m · tầng hầm",
      "Khối A|8 × 6 m · tầng 1–2",
    ]);
    expect(nhan(cay).filter((x) => x.startsWith("Tầng") || x.startsWith("Mái") || x.startsWith("Dốc"))).toEqual([
      "Tầng hầm|3,3 m · 0 phòng",
      "Tầng 1|3,3 m · 2 phòng",
      "Tầng 2|3,1 m · 1 phòng",
      "Mái bằng MB|tường chắn 1,1 m · trên tầng 2",
      "Dốc xe DX|3,6 × 19 m · xuống tầng hầm",
    ]);
  });
  it("cao độ tầng tính từ ±0.00 ở tầng 1", () => {
    expect(viTri("H1", bt, KH)).toBe("Sàn ở cao độ -3,3 m");
    expect(viTri("T1", bt, KH)).toBe("Sàn ở cao độ 0 m");
    expect(viTri("DX", bt, KH)).toBe("Từ sân xuống tầng hầm");
  });
  it("cấu kiện máy sinh ra trỏ về mục sinh ra nó", () => {
    expect(timChon("DX", bt)?.muc).toBe("doc_xe");
    expect(mucTuCauKien("MB-TC", bt)).toBe("MB");
    expect(mucTuCauKien("NEN-1", bt)).toBe("T1");
    expect(mucTuCauKien("NEN-H1-1", bt)).toBe("H1");
  });
});

describe("văn phòng: vách kính treo, lam che nắng, vườn trên mái", () => {
  const kh: KhuonMau = {
    ...KH,
    muc: {
      ...KH.muc,
      vach_kinh: {
        nhan: "Vách kính treo",
        truong: [
          {
            khoa: "canh",
            nhan: "Mặt nhà",
            kieu: "chon",
            lua_chon: [
              ["truoc", "Phía trước (giáp đường)"],
              ["trai", "Bên trái"],
            ],
          },
        ],
      },
      lam: { nhan: "Lam che nắng", truong: [{ khoa: "canh", nhan: "Mặt nhà", kieu: "chon", lua_chon: [["phai", "Bên phải"]] }] },
    },
  };
  const bt: BanThietKe = {
    ...BT,
    tang: [{ id: "H1", ten: "Tầng hầm", cao_m: 3.3, ham: true }, ...BT.tang],
    khoi: [{ id: "A", hcn: { x: 1, y: 1, rong: 8, sau: 6 }, tu_tang: "H1", den_tang: "T2", luoi_cot_m: 8 }],
    mai: [{ id: "MB", kieu: "bang", hcn: { x: 1, y: 1, rong: 8, sau: 6 }, tren_tang: "T2", lan_can: "kinh", vuon: true }],
    vach_kinh: [{ id: "VK", khoi: "A", canh: "truoc" }],
    lam: [{ id: "LM", khoi: "A", canh: "phai", tu_tang: "T2", den_tang: null }],
  };
  const cay = cayThietKe(bt, kh);
  it("cây có vách kính, lam; tầng trống thì theo khối, bỏ tầng hầm", () => {
    expect(nhan(cay).filter((x) => /^(Vách|Lam|Mái)/.test(x))).toEqual([
      "Mái bằng MB|lan can kính · vườn · trên tầng 2",
      "Vách kính VK|mặt phía trước · tầng 1–2",
      "Lam che nắng LM|mặt bên phải · tầng 2",
    ]);
    expect(viTri("VK", bt, kh)).toBe("Khối A · mặt phía trước · tầng 1–2");
    expect(timChon("LM", bt)?.muc).toBe("lam");
  });
  it("bấm đố, tấm kính, lam, cỏ, bồn cây trong hình 3D về mục sinh ra nó", () => {
    expect(mucTuCauKien("VK-T1", bt)).toBe("VK");
    expect(mucTuCauKien("VK-T2-K012", bt)).toBe("VK");
    expect(mucTuCauKien("VK-T2-D003", bt)).toBe("VK");
    expect(mucTuCauKien("LM", bt)).toBe("LM");
    expect(mucTuCauKien("MB-CO", bt)).toBe("MB");
    expect(mucTuCauKien("MB-BON", bt)).toBe("MB");
    expect(mucTuCauKien("MB-LC", bt)).toBe("MB");
  });
});
