import { describe, expect, it } from "vitest";
import { placeBays, placeCrane, placeDoor, placeRect, placeSide, type Placement } from "./placement";
import { C, sample } from "./testHouse";

describe("đặt bản sao", () => {
  const room = { x: 2, y: 1, rong: 5, sau: 3 };
  const moved: Placement = { axis: "x", sign: 1, offset: 10 };
  const mirrored: Placement = { axis: "x", sign: -1, offset: 20 }; // soi gương qua x = 10

  it("dời thì chỉ đổi toạ độ", () => {
    expect(placeRect(room, moved)).toEqual({ ...room, x: 12 });
    expect(placeDoor(C("D", "A", "trai", 1), room, moved)).toEqual({ canh: "trai", cach_m: 1 });
  });
  it("soi gương trái phải: đổi cạnh trái phải, cửa ở cạnh trước sau đếm từ đầu kia", () => {
    expect(placeRect(room, mirrored)).toEqual({ ...room, x: 13 });
    expect(["trai", "phai", "truoc", "sau"].map((c) => placeSide(c, mirrored))).toEqual(["phai", "trai", "truoc", "sau"]);
    expect(placeDoor(C("D", "A", "truoc", 1), room, mirrored)).toEqual({ canh: "truoc", cach_m: 4 });
    expect(placeDoor(C("D", "A", "trai", 1), room, mirrored)).toEqual({ canh: "phai", cach_m: 1 });
    expect(placeDoor(C("D", "A", "sau", null), room, mirrored)).toEqual({ canh: "sau", cach_m: null });
  });
  it("soi gương trước sau: gian theo chiều sâu xếp ngược lại, gian theo bề ngang giữ nguyên", () => {
    const k = { id: "K", hcn: room, tu_tang: "T1", den_tang: "T1", nhip_x_m: [2, 3], nhip_y_m: [1, 2] };
    expect(placeBays(k, { axis: "y", sign: -1, offset: 9 })).toEqual({ nhip_y_m: [2, 1] });
    expect(placeBays(k, moved)).toEqual({});
  });
  it("cầu trục ở nhịp đầu thành nhịp cuối khi soi gương qua cạnh ngắn của xưởng", () => {
    const factory = sample("nha-xuong");
    const hall = factory.khoi.find((k) => k.id === "XA")!; // dài theo x, hai nhịp 18 m theo chiều sâu
    const crane = { id: "CT", khoi: hall.id, nhip: 1 };
    expect(placeCrane(factory, crane, { axis: "y", sign: -1, offset: 0 })).toBe(2);
    expect(placeCrane(factory, crane, { axis: "x", sign: -1, offset: 0 })).toBe(1);
  });
});
