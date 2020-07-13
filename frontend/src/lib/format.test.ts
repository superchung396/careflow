import { describe, expect, it } from "vitest";

import { age, humanDuration, nextHalfHour, slaLabel, titleCase } from "./format";

describe("humanDuration", () => {
  it.each([
    [30, "1m"],
    [45 * 60, "45m"],
    [3 * 3600, "3h"],
    [3 * 3600 + 15 * 60, "3h 15m"],
    [2 * 86400, "2d"],
    [2 * 86400 + 5 * 3600, "2d 5h"],
    [-3600, "1h"],
  ])("%i seconds -> %s", (secs, expected) => {
    expect(humanDuration(secs)).toBe(expected);
  });
});

describe("slaLabel", () => {
  it("describes each SLA state", () => {
    expect(slaLabel("breached", -7200)).toBe("Overdue 2h");
    expect(slaLabel("at_risk", 1800)).toBe("Due in 30m");
    expect(slaLabel("on_track", 86400 * 3)).toBe("3d left");
    expect(slaLabel("met", null)).toBe("Met");
    expect(slaLabel("not_applicable", null)).toBe("N/A");
  });
});

describe("age", () => {
  it("accounts for birthdays not yet reached this year", () => {
    const today = new Date(2026, 5, 15); // 15 June 2026
    expect(age("1980-06-15", today)).toBe(46);
    expect(age("1980-06-16", today)).toBe(45);
    expect(age("1980-12-01", today)).toBe(45);
  });
});

describe("nextHalfHour", () => {
  it("rounds up to the next :00 or :30", () => {
    expect(nextHalfHour(new Date(2026, 0, 1, 9, 10)).getMinutes()).toBe(30);
    const d = nextHalfHour(new Date(2026, 0, 1, 9, 40));
    expect([d.getHours(), d.getMinutes()]).toEqual([10, 0]);
  });
});

it("titleCase", () => {
  expect(titleCase("not_applicable")).toBe("Not Applicable");
});
