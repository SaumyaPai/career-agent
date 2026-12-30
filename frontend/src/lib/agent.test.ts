import { describe, expect, it } from "vitest";
import { dayLabel, hourLabel, localDate } from "./agent";
import { deviceName, isIos } from "./push";

describe("daily agent helpers", () => {
  it("labels hours and days", () => {
    expect([hourLabel(0), hourLabel(7), hourLabel(12), hourLabel(19)]).toEqual([
      "12:00 am",
      "7:00 am",
      "12:00 pm",
      "7:00 pm",
    ]);
    expect(dayLabel("2026-12-30")).toMatch(/Wednesday.*30.*December/);
    expect(localDate(new Date(2026, 11, 30, 23, 59))).toBe("2026-12-30");
  });

  it("knows an iPhone", () => {
    const iphone = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15";
    expect(isIos(iphone)).toBe(true);
    expect(deviceName(iphone)).toBe("iPhone");
    expect(deviceName("Mozilla/5.0 (Linux; Android 15)")).toBe("Android phone");
  });
});
