import { describe, expect, it } from "vitest";
import { FOUR_DEMO_QUERIES, PERSONA_PACKS } from "./data/demoPacks";

describe("NeuroRoute demo packs", () => {
  it("provides 4 quick demo queries spanning multiple tiers", () => {
    expect(FOUR_DEMO_QUERIES.length).toBe(4);
    expect(FOUR_DEMO_QUERIES.some((q) => q.tierHint.includes("T1"))).toBe(true);
    expect(FOUR_DEMO_QUERIES.some((q) => q.tierHint.includes("High-Risk"))).toBe(true);
  });

  it("provides query packs for all 3 personas", () => {
    expect(PERSONA_PACKS.helpdesk.length).toBeGreaterThan(0);
    expect(PERSONA_PACKS.student.length).toBeGreaterThan(0);
    expect(PERSONA_PACKS.triage.length).toBeGreaterThan(0);
  });
});
