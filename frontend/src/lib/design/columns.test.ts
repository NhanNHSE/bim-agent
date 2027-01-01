import { describe, expect, it } from "vitest";
import { describeColumn, movableColumn, moveColumn, snapColumn } from "./columns";
import { NHA } from "./testHouse";
import type { BanThietKe } from "./types";

/** Hiên rộng 4 m (x 3–7, y 0,4–2) dưới ban công cùng cỡ; hàng cột ở y = 0,7. C1 chồng thẳng với C1T ở tầng 2. */
const HIEN = { x: 3, y: 0.4, rong: 4, sau: 1.6 };
const design: BanThietKe = {
  ...NHA,
  ban_cong: [
    { id: "HIEN", ten: "Hiên", tang: "T1", hcn: HIEN },
    { id: "BC", ten: "Ban công", tang: "T2", hcn: HIEN },
  ],
  cot: [
    { id: "C1", x: 3.3, y: 0.7, tang: "T1" }, { id: "C2", x: 6.5, y: 0.7, tang: "T1" },
    { id: "C1T", x: 3.3, y: 0.7, tang: "T2" }, { id: "C9", x: 12, y: 5, tang: "T1" },
  ],
};
const col = (id: string) => movableColumn(design, design.cot!.find((c) => c.id === id)!);

describe("kéo cột", () => {
  it("bước 5 cm, giữ thẳng hàng với cột bên cạnh, cột tầng trên đi theo", () => {
    const m = col("C1");
    const at = snapColumn(design, m, 3.92, 0.74);
    expect(at).toEqual({ x: 3.9, y: 0.7, note: "" });
    expect(moveColumn(m, at).map((o) => ("id" in o ? o.id : ""))).toEqual(["C1", "C1T"]);
    expect(moveColumn(m, { x: 3.3, y: 0.7 })).toEqual([]);
    expect(describeColumn(design, m, at)).toBe("Cột C1, tim cách cột C2 2,6 m. Dời cả 2 cột chồng thẳng nhau.");
  });
  it("bắt dính vào chỗ đối xứng qua giữa hiên", () => {
    expect(snapColumn(design, col("C1"), 3.55, 0.7)).toEqual({ x: 3.5, y: 0.7, note: "Đối xứng với cột C2." });
  });
  it("cả thân cột nằm trong hiên", () => {
    const at = snapColumn(design, col("C1"), 1, 5);
    expect([at.x, at.y]).toEqual([3.16, 1.84]); // cột đường kính 0,32 m
    expect(at.note).toBe("Cột chỉ dời trong phạm vi hiên.");
  });
  it("không đặt chồng lên cột khác", () => {
    const at = snapColumn(design, col("C1"), 6.45, 0.75);
    expect([at.x, at.y, at.note]).toEqual([3.3, 0.7, "Vướng cột C2, chưa đặt được ở đó."]);
  });
  it("cột đứng riêng ngoài sân chỉ bị chặn ở ranh đất", () => {
    expect(snapColumn(design, col("C9"), 20, 4.01)).toMatchObject({ x: 14, y: 4 });
  });
});
