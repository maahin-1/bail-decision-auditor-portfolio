import { describe, expect, it } from "vitest";
import { ANY, decided, matchOrders, orderUrl } from "./orders";
import type { OrdersDoc } from "../types";

const doc: OrdersDoc = {
  n: 8, min_cell: 5, base_url: "https://bucket.example", release_id: "test",
  dicts: { courts: ["Alpha", "Beta"], categories: ["Murder", "Narcotics"], bail_types: ["Regular", "Anticipatory"], outcomes: ["granted", "denied"] },
  rows: [
    [0, 0, 0, 0, 2023, 1, "302", "data/pdf/a.pdf"], [0, 0, 0, 0, 2022, 5, "302;34", "data/pdf/b.pdf"],
    [0, 0, 0, 1, 2022, 4, "302", "data/pdf/c.pdf"], [0, 0, 0, 0, 2021, 3, "302", "data/pdf/d.pdf"],
    [0, 0, 0, 0, 2021, 2, "302", "data/pdf/e.pdf"], [1, 1, 0, 1, 2020, 12, "", "data/pdf/f.pdf"],
    [1, 1, 0, 0, 2020, 11, "", "data/pdf/g.pdf"], [1, 1, 1, 0, 2020, 10, "", "data/pdf/h.pdf"],
  ],
};

describe("matchOrders", () => {
  it("lists orders for a group of at least the minimum size and applies the outcome filter after it", () => {
    const all = matchOrders(doc, { court: "Alpha", category: "Murder", bail: "Regular", outcome: ANY });
    expect(all).toMatchObject({ groupN: 5, granted: 4, enough: true });
    expect(all.rows).toHaveLength(5);
    const denied = matchOrders(doc, { court: "Alpha", category: "Murder", bail: "Regular", outcome: "denied" });
    expect(denied.groupN).toBe(5);
    expect(denied.rows).toHaveLength(1);
  });

  it("lists nothing, not even a count of rows, when the group is below the minimum size", () => {
    const small = matchOrders(doc, { court: "Beta", category: "Narcotics", bail: "Regular", outcome: ANY });
    expect(small).toMatchObject({ groupN: 2, enough: false, rows: [] });
    expect(matchOrders(doc, { court: "Beta", category: "Narcotics", bail: "Regular", outcome: "granted" }).rows).toEqual([]);
  });

  it("treats Any as no filter and an unknown choice as no match", () => {
    expect(matchOrders(doc, { court: ANY, category: ANY, bail: ANY, outcome: ANY }).groupN).toBe(8);
    expect(matchOrders(doc, { court: "Nowhere", category: ANY, bail: ANY, outcome: ANY })).toMatchObject({ groupN: 0, enough: false });
  });

  it("formats the decision month and builds the link from the bucket path", () => {
    expect(decided(doc.rows[0])).toBe("Jan 2023");
    expect(orderUrl(doc, doc.rows[0])).toBe("https://bucket.example/data/pdf/a.pdf");
  });
});
