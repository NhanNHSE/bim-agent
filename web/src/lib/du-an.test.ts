import { describe, expect, it } from "vitest";
import {
  chonMan,
  docGia,
  donVi,
  nhomPhan,
  theHopLe,
  goiYNhanh,
  hienTheoTang,
  hoaDau,
  nhanDauTrang,
  nhanMuc,
  nhoSua,
  soanTraLoi,
  tachCach,
  tachGiaDinh,
  tenTai,
  tienDo,
  tieuDeKetQua,
  type Buoc,
  type DongChiPhi,
  type KetQua,
  type MauThuan,
  type Viec,
} from "./du-an";

const b = (trang_thai: Buoc["trang_thai"]): Buoc => ({
  tieu_de: "x",
  chi_tiet: "",
  trang_thai,
  vong: 0,
  luc: "",
  cong_cu: "",
});

describe("màn đang làm", () => {
  it("tách giả định thành tên và giá trị", () => {
    expect(tachGiaDinh("Chiều cao tầng: 3,9 / 3,6 / 3,3 m")).toEqual(["Chiều cao tầng", "3,9 / 3,6 / 3,3 m"]);
    expect(tachGiaDinh("Móng đơn dưới cột")).toEqual(["", "Móng đơn dưới cột"]);
  });
  it("tiến độ đếm cả bước lỗi là đã qua", () => {
    expect(tienDo([b("xong"), b("loi"), b("chay"), b("cho")])).toEqual({ xong: 2, tong: 4 });
  });
  it("nhãn đầu trang", () => {
    const d = { trang_thai: "dang_lam" as const, nhan: "Agent đang làm", vong: 2, vong_toi_da: 8, mau_thuan: [] };
    expect(nhanDauTrang(d)).toBe("Đang thiết kế · vòng 2 / 8");
    expect(nhanDauTrang({ ...d, vong: 0 })).toBe("Đang thiết kế · vòng 1 / 8");
    expect(nhanDauTrang({ ...d, nhan: "Đang xuất bản vẽ và chi phí" })).toBe("Đang xuất bản vẽ và chi phí");
    expect(nhanDauTrang({ ...d, trang_thai: "hoi_lai", mau_thuan: [{ van_de: "a", cach_xu_ly: [] }] })).toBe(
      "Cần bạn trả lời · 1 câu",
    );
  });
  it("viết hoa chữ đầu tiếng Việt", () => {
    expect(hoaDau("đường thoát nạn hẹp")).toBe("Đường thoát nạn hẹp");
  });
});

describe("màn hỏi lại", () => {
  const mt: MauThuan[] = [
    { van_de: "Lô 4 m không đỗ được 2 ô tô song song", cach_xu_ly: ["Chỉ đỗ 1 ô tô — giữ phòng khách", "Bỏ chỗ đỗ"] },
    { van_de: "3 phòng không thể cùng ra mặt tiền", cach_xu_ly: ["Giếng trời - phòng giữa nhỏ hơn"] },
  ];
  it("tách tên cách xử lý và lời giải thích", () => {
    expect(tachCach("Chỉ đỗ 1 ô tô — giữ phòng khách ở tầng 1")).toEqual({
      nhan: "Chỉ đỗ 1 ô tô",
      ta: "giữ phòng khách ở tầng 1",
    });
    expect(tachCach("Bỏ chỗ đỗ")).toEqual({ nhan: "Bỏ chỗ đỗ", ta: "" });
    expect(tachCach("Nhà 4-5 tầng")).toEqual({ nhan: "Nhà 4-5 tầng", ta: "" }); // gạch nối trong chữ không tách
  });
  it("soạn lời trả lời từ các lựa chọn", () => {
    expect(soanTraLoi(mt, [0, 0])).toBe(
      'Chỗ 1 (Lô 4 m không đỗ được 2 ô tô song song): tôi chọn "Chỉ đỗ 1 ô tô".\n' +
        'Chỗ 2 (3 phòng không thể cùng ra mặt tiền): tôi chọn "Giếng trời".',
    );
    expect(soanTraLoi(mt, [1, null])).toBe('Chỗ 1 (Lô 4 m không đỗ được 2 ô tô song song): tôi chọn "Bỏ chỗ đỗ".');
  });
});

describe("màn kết quả", () => {
  const kq = {} as KetQua;
  const viec = (loai: string, trang_thai: string): Viec => ({ so: 1, loai, trang_thai });

  it("chọn màn theo trạng thái và việc đang chạy", () => {
    expect(chonMan({ trang_thai: "hoi_lai", ket_qua: kq, viec: [] })).toBe("hoi_lai");
    expect(chonMan({ trang_thai: "xong", ket_qua: kq, viec: [viec("thiet_ke", "xong")] })).toBe("ket_qua");
    // đang xuất file vẫn ở màn kết quả; agent sửa theo lời nhắn hay hoàn tác thì sang màn đang làm
    expect(chonMan({ trang_thai: "dang_lam", ket_qua: kq, viec: [viec("xuat", "dang_chay")] })).toBe("ket_qua");
    expect(chonMan({ trang_thai: "dang_lam", ket_qua: kq, viec: [viec("tra_loi", "cho")] })).toBe("dang_lam");
    expect(chonMan({ trang_thai: "dang_lam", ket_qua: kq, viec: [viec("hoan_tac", "dang_chay")] })).toBe("dang_lam");
    expect(chonMan({ trang_thai: "loi", ket_qua: null, viec: [viec("thiet_ke", "loi")] })).toBe("dang_lam");
  });

  it("tiêu đề thẻ báo cáo", () => {
    expect(tieuDeKetQua({ ly_do: "dat", so_vong: 4 })).toBe("Đã xong sau 4 vòng");
    expect(tieuDeKetQua({ ly_do: "dat", so_vong: 0 })).toBe("Đã xong");
    expect(tieuDeKetQua({ ly_do: "het_vong", so_vong: 6 })).toBe("Agent dừng sau 6 vòng");
    expect(tieuDeKetQua({ ly_do: "hoan_tac", so_vong: 1 })).toBe("Đã quay lại bản trước");
  });

  it("nhãn mục kiểm tra", () => {
    expect(nhanMuc("dat")).toBe("Đạt");
    expect(nhanMuc("canh_bao")).toBe("Đạt, có cảnh báo");
    expect(nhanMuc("loi")).toBe("Có lỗi");
  });

  it("lọc theo tầng hiện tầng chọn và các tầng dưới", () => {
    const tang = [
      { ten: "Tầng 1", cao: 0 },
      { ten: "Tầng 2", cao: 3.6 },
      { ten: "Mái", cao: 7.2 },
    ];
    expect(hienTheoTang("Mái", tang, null)).toBe(true);
    expect(hienTheoTang("Tầng 1", tang, "Tầng 2")).toBe(true);
    expect(hienTheoTang("Tầng 2", tang, "Tầng 2")).toBe(true);
    expect(hienTheoTang("Mái", tang, "Tầng 2")).toBe(false);
    expect(hienTheoTang("", tang, "Tầng 1")).toBe(true); // không thuộc tầng nào: luôn hiện
  });

  it("gợi ý sửa nhanh bỏ trùng, viết hoa, tối đa 4", () => {
    const k = {
      goi_y: ["nên thêm cửa sổ cho phòng ngủ 2.", "nên thêm cửa sổ cho phòng ngủ 2", "nới hành lang tầng 2"],
      anh: { diem: 7.5, tieu_chi: [], can_sua: ["Thêm diềm mái", "Cửa sổ to hơn", "Sơn tường sáng hơn"] },
    };
    expect(goiYNhanh(k)).toEqual([
      "Nên thêm cửa sổ cho phòng ngủ 2",
      "Nới hành lang tầng 2",
      "Thêm diềm mái",
      "Cửa sổ to hơn",
    ]);
    expect(goiYNhanh({ goi_y: [], anh: null })).toEqual([]);
  });

  it("lời nhờ sửa cấu kiện đang chọn", () => {
    expect(nhoSua({ ten: "Cửa sổ phòng ngủ 1", id: "W2", tang: "Tầng 2" })).toBe("Cửa sổ phòng ngủ 1 (W2, Tầng 2): ");
    expect(nhoSua({ ten: "Mái", id: "M1", tang: "" })).toBe("Mái (M1): ");
  });

  it("tên file khi tải", () => {
    expect(tenTai("/api/du-an/nha-a/file/xuat/v003/model.ifc", "nha-a")).toBe("nha-a-model.ifc");
    expect(tenTai("/api/du-an/nha-a/mo-hinh/3", "nha-a")).toBe("nha-a-mo-hinh.glb");
  });
});

describe("màn bản vẽ, khối lượng", () => {
  it("thẻ là một phần đường dẫn", () => {
    expect(theHopLe(undefined)).toBe("");
    for (const t of ["anh", "bao-cao", "ban-ve", "khoi-luong"]) expect(theHopLe(t)).toBe(t);
    expect(theHopLe("linh-tinh")).toBeNull();
  });

  it("đơn vị viết như người đọc", () => {
    expect(donVi("m3")).toBe("m³");
    expect(donVi("m2")).toBe("m²");
    expect(donVi("tấn")).toBe("tấn");
  });

  it("đọc đơn giá người dùng gõ", () => {
    expect(docGia("1.950.000")).toBe(1950000);
    expect(docGia(" 2 000 000 đ ")).toBe(2000000);
    expect(docGia("450000")).toBe(450000);
    expect(docGia("")).toBeNull(); // xoá trắng = về giá mẫu
    expect(docGia("rẻ")).toBeUndefined();
    expect(docGia("-5")).toBeUndefined();
    expect(docGia("1,5")).toBeUndefined(); // đồng không có phần lẻ; dấu phẩy dễ là gõ nhầm
  });

  it("gom dòng theo phần, giữ thứ tự, cộng thành tiền", () => {
    const d = (phan: string, thanh_tien: number) => ({ phan, thanh_tien }) as DongChiPhi;
    const g = nhomPhan([d("Phần ngầm", 10), d("Phần ngầm", 5), d("Phần thân", 7)]);
    expect(g.map((x) => [x.phan, x.dong.length, x.cong])).toEqual([
      ["Phần ngầm", 2, 15],
      ["Phần thân", 1, 7],
    ]);
  });
});
