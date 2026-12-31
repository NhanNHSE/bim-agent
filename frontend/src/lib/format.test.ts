import { describe, expect, it } from "vitest";
import { formatDuration, formatMoney, formatNumber } from "./format";
import { match } from "../router";

describe("số kiểu Việt", () => {
  it("dấu chấm ngăn nghìn, dấu phẩy thập phân", () => {
    expect(formatNumber(1448.28, 2)).toBe("1.448,28");
    expect(formatNumber(7.3)).toBe("7,3");
    expect(formatNumber(12)).toBe("12");
    expect(formatNumber(null)).toBe("–");
  });
  it("thời gian và tiền", () => {
    expect(formatDuration(45)).toBe("45 giây");
    expect(formatDuration(498)).toBe("8,3 phút");
    expect(formatMoney(2_060_000_000)).toBe("2,06 tỷ đồng");
    expect(formatMoney(7_330_000)).toBe("7,3 triệu đồng");
  });
});

describe("định tuyến", () => {
  it("ghép mẫu đường dẫn", () => {
    expect(match("/du-an/:ma/ban-ve", "/du-an/biet-thu-1/ban-ve")).toEqual({ ma: "biet-thu-1" });
    expect(match("/du-an/:ma", "/du-an/biet-thu-1/ban-ve")).toBeNull();
    expect(match("/", "/")).toEqual({});
  });
});
