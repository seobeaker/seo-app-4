import { describe, expect, it } from "vitest";
import { gaugePos, logTicks, nf, shortUrl, statusClass } from "./format";

describe("format helpers", () => {
  it("shortens urls", () => {
    expect(shortUrl("https://www.shop.com/a/b/?x=1")).toBe("shop.com/a/b");
    expect(shortUrl("https://shop.com/")).toBe("shop.com");
    expect(shortUrl("not a url")).toBe("not a url");
  });
  it("formats numbers", () => {
    expect(nf(1380)).toBe("1,380");
    expect(nf(null)).toBe("–");
  });
  it("places gauge markers and clamps", () => {
    expect(gaugePos(1, 0.5, 1.5)).toBeCloseTo(0.5);
    expect(gaugePos(3, 0.5, 1.5)).toBe(1);
    expect(gaugePos(null, 0, 1)).toBeNull();
  });
  it("makes log ticks", () => {
    expect(logTicks(640)).toEqual([1, 10, 100]);
    expect(logTicks(1000)).toEqual([1, 10, 100, 1000]);
  });
  it("maps status to colour classes", () => {
    expect(statusClass("OK")).toBe("ok");
    expect(statusClass("Gap")).toBe("bad");
    expect(statusClass("Fix meta")).toBe("warn");
    expect(statusClass("Phase 2")).toBe("muted");
  });
});
