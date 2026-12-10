import { describe, expect, it } from "vitest";
import { match } from "../router";
import { phut, so, tien } from "./so";

describe("số kiểu Việt", () => {
  it("dấu chấm ngăn nghìn, dấu phẩy thập phân", () => {
    expect(so(1448.28, 2)).toBe("1.448,28");
    expect(so(7.3)).toBe("7,3");
    expect(so(12)).toBe("12");
    expect(so(null)).toBe("–");
  });
  it("thời gian và tiền", () => {
    expect(phut(45)).toBe("45 giây");
    expect(phut(498)).toBe("8,3 phút");
    expect(tien(2_060_000_000)).toBe("2,06 tỷ đồng");
    expect(tien(7_330_000)).toBe("7,3 triệu đồng");
  });
});

describe("định tuyến", () => {
  it("ghép mẫu đường dẫn", () => {
    expect(match("/du-an/:ma/ban-ve", "/du-an/biet-thu-1/ban-ve")).toEqual({ ma: "biet-thu-1" });
    expect(match("/du-an/:ma", "/du-an/biet-thu-1/ban-ve")).toBeNull();
    expect(match("/", "/")).toEqual({});
  });
});
