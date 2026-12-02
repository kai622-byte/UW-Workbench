import { describe, expect, it } from "vitest";

import { addressWords, countyIndex, countyKey, findCounty, matchCounties, satelliteViewUrl } from "./maps";

describe("satelliteViewUrl", () => {
  it("opens Google Maps at the address in satellite view", () => {
    expect(satelliteViewUrl({ street: "6803 Market Blvd", city: "Des Moines", state: "IA", postal_code: "50309" })).toBe(
      "https://www.google.com/maps?q=6803%20Market%20Blvd%2C%20Des%20Moines%2C%20IA%2050309&t=k",
    );
  });

  it("encodes a hash and an ampersand so they stay in the address", () => {
    const url = satelliteViewUrl({ street: "12 Mill & Main St #4", city: "Ames", state: "IA", postal_code: "50010" });
    expect(url).toBe("https://www.google.com/maps?q=12%20Mill%20%26%20Main%20St%20%234%2C%20Ames%2C%20IA%2050010&t=k");
    expect(new URL(url!).searchParams.get("q")).toBe("12 Mill & Main St #4, Ames, IA 50010");
    expect(new URL(url!).searchParams.get("t")).toBe("k");
  });

  it("leaves an empty part out", () => {
    expect(addressWords({ street: "", city: "Des Moines", state: "IA", postal_code: " " })).toBe("Des Moines, IA");
    expect(addressWords({ street: "1 Elm St", city: null, state: null, postal_code: "50309" })).toBe("1 Elm St, 50309");
    expect(satelliteViewUrl({ street: "1 Elm St", city: "", state: "", postal_code: "" })).toBe(
      "https://www.google.com/maps?q=1%20Elm%20St&t=k",
    );
  });

  it("gives no link with no street and no city", () => {
    expect(satelliteViewUrl({ street: "", city: " ", state: "IA", postal_code: "50309" })).toBeNull();
  });
});

// The same table as COUNTY_NAMES in api/tests/test_portfolio_exposure.py: the API merges
// county parts by the rule the map matches outlines by, so the two must not drift.
const COUNTY_NAMES: [string, string][] = [
  ["Polk", "polk"],
  ["Polk County", "polk"],
  ["POLK  county", "polk"],
  ["East Baton Rouge Parish", "east baton rouge"],
  ["St. Louis", "st louis"],
  ["Saint Louis County", "st louis"],
  ["St. Louis city", "st louis|city"],
  ["Sainte Genevieve County", "ste genevieve"],
  ["Doña Ana County", "dona ana"],
  ["O\u2019Brien County", "obrien"],
  ["Anchorage Municipality", "anchorage"],
  ["Juneau City and Borough", "juneau"],
  ["Carson City", "carson|city"],
  ["James City County", "james"],
  ["Matanuska-Susitna Borough", "matanuska susitna"],
  ["Valdez-Cordova Census Area", "valdez cordova"],
];

describe("countyKey", () => {
  it.each(COUNTY_NAMES)("reads %s as %s", (name, expected) => {
    const { key, city } = countyKey(name);
    expect(city ? `${key}|city` : key).toBe(expected);
  });
});

describe("findCounty", () => {
  const index = countyIndex([
    { id: "19153", name: "Polk" },
    { id: "12105", name: "Polk" },
    { id: "22033", name: "East Baton Rouge" },
    { id: "27137", name: "St. Louis" },
    { id: "29189", name: "St. Louis" },
    { id: "29510", name: "St. Louis" },
    { id: "02020", name: "Anchorage" },
    { id: "35013", name: "Doña Ana" },
  ]);

  it("matches a name with or without its kind, in any case and punctuation", () => {
    expect(countyKey("Polk County")).toEqual({ key: "polk", city: false });
    expect(findCounty(index, "IA", "Polk County")).toBe("19153");
    expect(findCounty(index, "ia", "polk")).toBe("19153");
    expect(findCounty(index, "FL", "POLK")).toBe("12105");
    expect(findCounty(index, "LA", "East Baton Rouge Parish")).toBe("22033");
    expect(findCounty(index, "MN", "Saint Louis County")).toBe("27137");
    expect(findCounty(index, "AK", "Anchorage Municipality")).toBe("02020");
    expect(findCounty(index, "NM", "Dona Ana County")).toBe("35013");
  });

  it("tells an independent city from the county of its name only by what the name says", () => {
    expect(findCounty(index, "MO", "St. Louis city")).toBe("29510");
    expect(findCounty(index, "MO", "St. Louis County")).toBe("29189");
  });

  it("places nothing it cannot match, and counts it", () => {
    expect(findCounty(index, "IA", "Nowhere")).toBeNull();
    expect(findCounty(index, "TX", "Polk")).toBeNull();
    const { found, missing } = matchCounties(index, [
      { state: "IA", county: "Polk" },
      { state: "IA", county: "Nowhere County" },
    ]);
    expect(found).toEqual([{ state: "IA", county: "Polk", id: "19153" }]);
    expect(missing).toEqual([{ state: "IA", county: "Nowhere County" }]);
  });
});

