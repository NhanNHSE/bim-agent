import { describe, expect, it } from "vitest";
import { capitalize, formatNumber, parsePrice, parseQuantity, quantityText, unitText } from "../format";
import {
  headerLabel, isAgentRunning, lastDesignJob, lastExportJob, parseTab, pickScreen, reportTitle, stepProgress,
  visibleOnStorey,
} from "./status";
import {
  checkLabel, composeAnswer, downloadName, editRequestText, groupBySection, quickSuggestions, splitAssumption,
  splitOption, unusedSuggestions,
} from "./text";
import type { Conflict, CostLine, Job, ProjectResult, Step } from "./types";

const b = (trang_thai: Step["trang_thai"]): Step => ({
  tieu_de: "x",
  chi_tiet: "",
  trang_thai,
  vong: 0,
  luc: "",
  cong_cu: "",
});

describe("màn đang làm", () => {
  it("tách giả định thành tên và giá trị", () => {
    expect(splitAssumption("Chiều cao tầng: 3,9 / 3,6 / 3,3 m")).toEqual(["Chiều cao tầng", "3,9 / 3,6 / 3,3 m"]);
    expect(splitAssumption("Móng đơn dưới cột")).toEqual(["", "Móng đơn dưới cột"]);
  });
  it("tiến độ đếm cả bước lỗi là đã qua", () => {
    expect(stepProgress([b("xong"), b("loi"), b("chay"), b("cho")])).toEqual({ done: 2, total: 4 });
  });
  it("nhãn đầu trang", () => {
    const d = { trang_thai: "dang_lam" as const, nhan: "Agent đang làm", vong: 2, vong_toi_da: 8, mau_thuan: [] };
    expect(headerLabel(d)).toBe("Đang thiết kế · vòng 2 / 8");
    expect(headerLabel({ ...d, vong: 0 })).toBe("Đang thiết kế · vòng 1 / 8");
    expect(headerLabel({ ...d, nhan: "Đang xuất bản vẽ và chi phí" })).toBe("Đang xuất bản vẽ và chi phí");
    expect(headerLabel({ ...d, trang_thai: "hoi_lai", mau_thuan: [{ van_de: "a", cach_xu_ly: [] }] })).toBe(
      "Cần bạn trả lời · 1 câu",
    );
  });
  it("viết hoa chữ đầu tiếng Việt", () => {
    expect(capitalize("đường thoát nạn hẹp")).toBe("Đường thoát nạn hẹp");
  });
});

describe("màn hỏi lại", () => {
  const mt: Conflict[] = [
    { van_de: "Lô 4 m không đỗ được 2 ô tô song song", cach_xu_ly: ["Chỉ đỗ 1 ô tô — giữ phòng khách", "Bỏ chỗ đỗ"] },
    { van_de: "3 phòng không thể cùng ra mặt tiền", cach_xu_ly: ["Giếng trời - phòng giữa nhỏ hơn"] },
  ];
  it("tách tên cách xử lý và lời giải thích", () => {
    expect(splitOption("Chỉ đỗ 1 ô tô — giữ phòng khách ở tầng 1")).toEqual({
      nhan: "Chỉ đỗ 1 ô tô",
      ta: "giữ phòng khách ở tầng 1",
    });
    expect(splitOption("Bỏ chỗ đỗ")).toEqual({ nhan: "Bỏ chỗ đỗ", ta: "" });
    expect(splitOption("Nhà 4-5 tầng")).toEqual({ nhan: "Nhà 4-5 tầng", ta: "" }); // gạch nối trong chữ không tách
  });
  it("soạn lời trả lời từ các lựa chọn", () => {
    expect(composeAnswer(mt, [0, 0])).toBe(
      'Chỗ 1 (Lô 4 m không đỗ được 2 ô tô song song): tôi chọn "Chỉ đỗ 1 ô tô".\n' +
        'Chỗ 2 (3 phòng không thể cùng ra mặt tiền): tôi chọn "Giếng trời".',
    );
    expect(composeAnswer(mt, [1, null])).toBe('Chỗ 1 (Lô 4 m không đỗ được 2 ô tô song song): tôi chọn "Bỏ chỗ đỗ".');
  });
});

describe("màn kết quả", () => {
  const kq = {} as ProjectResult;
  const viec = (loai: string, trang_thai: string): Job => ({ so: 1, loai, trang_thai });

  it("chọn màn theo trạng thái và việc đang chạy", () => {
    expect(pickScreen({ trang_thai: "hoi_lai", ket_qua: kq, viec: [] })).toBe("hoi_lai");
    expect(pickScreen({ trang_thai: "xong", ket_qua: kq, viec: [viec("thiet_ke", "xong")] })).toBe("ket_qua");
    // đang xuất file vẫn ở màn kết quả; agent sửa theo lời nhắn hay hoàn tác thì sang màn đang làm
    expect(pickScreen({ trang_thai: "dang_lam", ket_qua: kq, viec: [viec("xuat", "dang_chay")] })).toBe("ket_qua");
    expect(pickScreen({ trang_thai: "dang_lam", ket_qua: kq, viec: [viec("render_goc", "dang_chay")] })).toBe("ket_qua");
    expect(pickScreen({ trang_thai: "dang_lam", ket_qua: kq, viec: [viec("tra_loi", "cho")] })).toBe("dang_lam");
    expect(pickScreen({ trang_thai: "dang_lam", ket_qua: kq, viec: [viec("hoan_tac", "dang_chay")] })).toBe("dang_lam");
    expect(pickScreen({ trang_thai: "loi", ket_qua: null, viec: [viec("thiet_ke", "loi")] })).toBe("dang_lam");
  });

  it("tiêu đề thẻ báo cáo", () => {
    expect(reportTitle({ ly_do: "dat", so_vong: 4 })).toBe("Đã xong sau 4 vòng");
    expect(reportTitle({ ly_do: "dat", so_vong: 0 })).toBe("Đã xong");
    expect(reportTitle({ ly_do: "het_vong", so_vong: 6 })).toBe("Agent dừng sau 6 vòng");
    expect(reportTitle({ ly_do: "hoan_tac", so_vong: 1 })).toBe("Đã quay lại bản trước");
  });

  it("nhãn mục kiểm tra", () => {
    expect(checkLabel("dat")).toBe("Đạt");
    expect(checkLabel("canh_bao")).toBe("Đạt, có cảnh báo");
    expect(checkLabel("loi")).toBe("Có lỗi");
  });

  it("lọc theo tầng hiện tầng chọn và các tầng dưới", () => {
    const tang = [
      { ten: "Tầng 1", cao: 0 },
      { ten: "Tầng 2", cao: 3.6 },
      { ten: "Mái", cao: 7.2 },
    ];
    expect(visibleOnStorey("Mái", tang, null)).toBe(true);
    expect(visibleOnStorey("Tầng 1", tang, "Tầng 2")).toBe(true);
    expect(visibleOnStorey("Tầng 2", tang, "Tầng 2")).toBe(true);
    expect(visibleOnStorey("Mái", tang, "Tầng 2")).toBe(false);
    expect(visibleOnStorey("", tang, "Tầng 1")).toBe(true); // không thuộc tầng nào: luôn hiện
  });

  it("gợi ý sửa nhanh bỏ trùng, viết hoa, tối đa 4", () => {
    const k = {
      goi_y: ["nên thêm cửa sổ cho phòng ngủ 2.", "nên thêm cửa sổ cho phòng ngủ 2", "nới hành lang tầng 2"],
      anh: { diem: 7.5, tieu_chi: [], can_sua: ["Thêm diềm mái", "Cửa sổ to hơn", "Sơn tường sáng hơn"] },
    };
    expect(quickSuggestions(k)).toEqual([
      "Nên thêm cửa sổ cho phòng ngủ 2",
      "Nới hành lang tầng 2",
      "Thêm diềm mái",
      "Cửa sổ to hơn",
    ]);
    expect(quickSuggestions({ goi_y: [], anh: null })).toEqual([]);
  });

  it("lời nhờ sửa cấu kiện đang chọn", () => {
    const element = { ten: "Cửa sổ phòng ngủ 1", id: "W2", tang: "Tầng 2" };
    expect(editRequestText(element)).toBe("Cửa sổ phòng ngủ 1 (W2, Tầng 2): ");
    expect(editRequestText({ ten: "Mái", id: "M1", tang: "" })).toBe("Mái (M1): ");
  });

  it("tên file khi tải", () => {
    expect(downloadName("/api/du-an/nha-a/file/xuat/v003/model.ifc", "nha-a")).toBe("nha-a-model.ifc");
    expect(downloadName("/api/du-an/nha-a/mo-hinh/3", "nha-a")).toBe("nha-a-mo-hinh.glb");
    expect(downloadName("/api/du-an/nha-a/file/xuat/v003/render/cat_1.png?t=17", "nha-a")).toBe("nha-a-cat_1.png");
  });

  it("render riêng một góc ảnh không phải việc thiết kế, cũng không phải xuất hồ sơ", () => {
    const d = { viec: [viec("thiet_ke", "xong"), viec("xuat", "loi"), viec("render_goc", "dang_chay")] };
    expect(lastDesignJob(d)?.loai).toBe("thiet_ke");
    expect(lastExportJob(d)?.loai).toBe("xuat");
    expect(isAgentRunning(d)).toBe(false);
  });
});

describe("màn bản vẽ, khối lượng", () => {
  it("thẻ là một phần đường dẫn", () => {
    expect(parseTab(undefined)).toBe("");
    for (const t of ["anh", "bao-cao", "ban-ve", "khoi-luong"]) expect(parseTab(t)).toBe(t);
    expect(parseTab("linh-tinh")).toBeNull();
  });

  it("đơn vị viết như người đọc", () => {
    expect(unitText("m3")).toBe("m³");
    expect(unitText("m2")).toBe("m²");
    expect(unitText("tấn")).toBe("tấn");
  });

  it("đọc đơn giá người dùng gõ", () => {
    expect(parsePrice("1.950.000")).toBe(1950000);
    expect(parsePrice(" 2 000 000 đ ")).toBe(2000000);
    expect(parsePrice("450000")).toBe(450000);
    expect(parsePrice("")).toBeNull(); // xoá trắng = về giá mẫu
    expect(parsePrice("rẻ")).toBeUndefined();
    expect(parsePrice("-5")).toBeUndefined();
    expect(parsePrice("1,5")).toBeUndefined(); // đồng không có phần lẻ; dấu phẩy dễ là gõ nhầm
  });

  it("gom dòng theo phần, giữ thứ tự, cộng thành tiền", () => {
    const d = (phan: string, thanh_tien: number) => ({ phan, thanh_tien }) as CostLine;
    const g = groupBySection([d("Phần ngầm", 10), d("Phần ngầm", 5), d("Phần thân", 7)]);
    expect(g.map((x) => [x.phan, x.dong.length, x.cong])).toEqual([
      ["Phần ngầm", 2, 15],
      ["Phần thân", 1, 7],
    ]);
  });
});

describe("hạng mục chi phí tự thêm", () => {
  it("đọc số lượng kiểu Việt Nam", () => {
    expect(parseQuantity("62,5")).toBe(62.5);
    expect(parseQuantity("2.5")).toBe(2.5);
    expect(parseQuantity("1.200")).toBe(1200); // chấm ngăn nghìn, như số hiện trong bảng
    expect(parseQuantity("1.200,75")).toBe(1200.75);
    expect(parseQuantity("0.500")).toBe(0.5);
    expect(parseQuantity(" ")).toBeNull();
    for (const s of ["-3", "ba", "1,2,3", "1.20.000", "5 m"]) expect(parseQuantity(s)).toBeUndefined();
  });
  it("đọc lại đúng số đã hiện", () => {
    for (const x of [1, 62.5, 1200, 12345.678, 0.5]) expect(parseQuantity(formatNumber(x, 3))).toBe(x);
  });
  it("đếm bộ, khoản thì không có số lẻ, trừ khi số lượng lẻ", () => {
    expect(quantityText(1, "bộ")).toBe("1");
    expect(quantityText(1.5, "bộ")).toBe("1,50");
    expect(quantityText(1200, "m")).toBe("1.200,00");
  });
  it("bỏ gợi ý đã có trong bảng", () => {
    const s = (ten: string) => ({ ten, don_vi: "bộ", khoi_luong: 1, ghi_chu: "" });
    const left = unusedSuggestions([s("Cổng"), s("Tường rào")], [{ ten: "cổng sắt mỹ thuật" }]);
    expect(left.map((x) => x.ten)).toEqual(["Tường rào"]);
  });
});
