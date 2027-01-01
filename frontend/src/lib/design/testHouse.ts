// Nhà thử dùng chung cho các test kéo thả.
import type { BanThietKe, Cua, Phong } from "./types";

export const P = (id: string, x: number, y: number, rong: number, sau: number, them: Partial<Phong> = {}): Phong => ({
  id, ten: `Phòng ${id}`, tang: "T1", loai: "ngu", hcn: { x, y, rong, sau }, ...them,
});
export const C = (id: string, phong: string, canh: string, cach_m: number | null, loai: Cua["loai"] = "cua_di", rong_m = 0.9): Cua => ({
  id, loai, mau: loai === "cua_di" ? "go" : "vom", phong, canh, cach_m, rong_m, cao_m: 2,
});
/** Tầng 1: A bên trái suốt chiều sâu; B, C bên phải chồng nhau. Tầng 2: một tường lệch 0,1 m so với tầng 1. */
export const NHA: BanThietKe = {
  tieu_de: "Nhà thử",
  khu_dat: { rong_m: 14, dai_m: 12 },
  tang: [{ id: "T1", ten: "Tầng 1", cao_m: 3.3 }, { id: "T2", ten: "Tầng 2", cao_m: 3.3 }],
  khoi: [{ id: "K", hcn: { x: 1, y: 2, rong: 10, sau: 8 }, tu_tang: "T1", den_tang: "T2" }],
  phong: [
    P("A", 1, 2, 5, 8), P("B", 6, 2, 5, 4), P("C", 6, 6, 5, 4),
    P("D", 1, 2, 5.62, 8, { tang: "T2" }), P("E", 6.62, 2, 4.38, 8, { tang: "T2" }),
  ],
  cua: [
    C("D1", "B", "trai", 2), C("W1", "A", "truoc", 1.5, "cua_so", 1.2), C("W2", "B", "truoc", 3.5, "cua_so", 1.2),
    C("W3", "C", "sau", null, "cua_so", 1),
  ],
  bac: [{ id: "BAC", hcn: { x: 3, y: 1.1, rong: 1.5, sau: 0.9 }, huong_xuong: "truoc" }],
};

export const phong = (design: BanThietKe, id: string) => design.phong.find((p) => p.id === id)!;
export const cua = (design: BanThietKe, id: string) => design.cua!.find((c) => c.id === id)!;

/** Sáu căn mẫu của dự án. */
export const SAMPLES = ["biet-thu", "chung-cu", "van-phong", "truong-hoc", "chua", "nha-xuong"];
const files = import.meta.glob<BanThietKe>("../../../../designs/*-mau.json", { eager: true, import: "default" });
export const sample = (name: string) => files[`../../../../designs/${name}-mau.json`];
