import { installed } from "./api/client";

export interface AddressParts {
  street: string | null;
  city: string | null;
  state: string | null;
  postal_code: string | null;
}

export function addressWords({ street, city, state, postal_code }: AddressParts): string {
  const place = [state, postal_code].map((part) => part?.trim() ?? "").filter(Boolean).join(" ");
  return [street, city, place].map((part) => part?.trim() ?? "").filter(Boolean).join(", ");
}

/**
 * Google Maps at the address, in satellite view (`t=k`), for a person to open in their own
 * browser. Null when there is no street and no city to find.
 */
export function satelliteViewUrl(address: AddressParts): string | null {
  if (installed) return null;
  if (!address.street?.trim() && !address.city?.trim()) return null;
  return `https://www.google.com/maps?q=${encodeURIComponent(addressWords(address))}&t=k`;
}

// The states' FIPS codes, as the map's outlines name them, and their postal codes.
export const STATE_POSTAL: Record<string, string> = {
  "01": "AL", "02": "AK", "04": "AZ", "05": "AR", "06": "CA", "08": "CO", "09": "CT", "10": "DE",
  "11": "DC", "12": "FL", "13": "GA", "15": "HI", "16": "ID", "17": "IL", "18": "IN", "19": "IA",
  "20": "KS", "21": "KY", "22": "LA", "23": "ME", "24": "MD", "25": "MA", "26": "MI", "27": "MN",
  "28": "MS", "29": "MO", "30": "MT", "31": "NE", "32": "NV", "33": "NH", "34": "NJ", "35": "NM",
  "36": "NY", "37": "NC", "38": "ND", "39": "OH", "40": "OK", "41": "OR", "42": "PA", "44": "RI",
  "45": "SC", "46": "SD", "47": "TN", "48": "TX", "49": "UT", "50": "VT", "51": "VA", "53": "WA",
  "54": "WV", "55": "WI", "56": "WY",
}; // prettier-ignore

export const STATE_NAMES: Record<string, string> = {
  AL: "Alabama", AK: "Alaska", AZ: "Arizona", AR: "Arkansas", CA: "California", CO: "Colorado",
  CT: "Connecticut", DE: "Delaware", DC: "District of Columbia", FL: "Florida", GA: "Georgia",
  HI: "Hawaii", ID: "Idaho", IL: "Illinois", IN: "Indiana", IA: "Iowa", KS: "Kansas",
  KY: "Kentucky", LA: "Louisiana", ME: "Maine", MD: "Maryland", MA: "Massachusetts",
  MI: "Michigan", MN: "Minnesota", MS: "Mississippi", MO: "Missouri", MT: "Montana",
  NE: "Nebraska", NV: "Nevada", NH: "New Hampshire", NJ: "New Jersey", NM: "New Mexico",
  NY: "New York", NC: "North Carolina", ND: "North Dakota", OH: "Ohio", OK: "Oklahoma",
  OR: "Oregon", PA: "Pennsylvania", RI: "Rhode Island", SC: "South Carolina", SD: "South Dakota",
  TN: "Tennessee", TX: "Texas", UT: "Utah", VT: "Vermont", VA: "Virginia", WA: "Washington",
  WV: "West Virginia", WI: "Wisconsin", WY: "Wyoming",
}; // prettier-ignore

const COUNTY_SUFFIX = /\s(county|parish|borough|census area|municipality|city and borough|city)$/;

/**
 * A county's name reduced for matching: lower case, no accents or punctuation, "Saint" as
 * "st", and its trailing kind ("County", "Parish", "city" …) taken off. `city` says the
 * last kind taken off was "city": an independent city, which shares its name with a
 * county in Virginia, Maryland and Missouri.
 */
export function countyKey(name: string): { key: string; city: boolean } {
  let key = name
    .normalize("NFKD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase()
    .replace(/[.'’]/g, "")
    .replace(/[^a-z0-9]+/g, " ")
    .trim()
    .replace(/^saint\s/, "st ")
    .replace(/^sainte\s/, "ste ");
  let city: boolean | null = null;
  for (let kind = COUNTY_SUFFIX.exec(key); kind; kind = COUNTY_SUFFIX.exec(key)) {
    city ??= kind[1] === "city";
    key = key.slice(0, kind.index).trim();
  }
  return { key, city: city ?? false };
}

export interface CountyOutline {
  /** The county's five-digit FIPS code: the state's two, then the county's three. */
  id: string;
  name: string;
}

export type CountyIndex = Map<string, { id: string; independent: boolean }[]>;

export function countyIndex(outlines: CountyOutline[]): CountyIndex {
  const index: CountyIndex = new Map();
  for (const county of outlines) {
    const postal = STATE_POSTAL[county.id.slice(0, 2)];
    if (!postal) continue;
    const at = `${postal}|${countyKey(county.name).key}`;
    // A county code of 500 or more is an independent city.
    const entry = { id: county.id, independent: Number(county.id.slice(2)) >= 500 };
    index.set(at, [...(index.get(at) ?? []), entry]);
  }
  return index;
}

/**
 * The outline a county named in a submission is, by its state and name; null when none
 * matches or two do that its name cannot tell apart. Never a guess.
 */
export function findCounty(index: CountyIndex, state: string, name: string): string | null {
  const { key, city } = countyKey(name);
  const found = index.get(`${state.trim().toUpperCase()}|${key}`) ?? [];
  if (found.length === 1) return found[0]!.id;
  const kind = found.filter((c) => c.independent === city);
  return kind.length === 1 ? kind[0]!.id : null;
}

/** Each item's county on the outlines, and the items that match none: never placed by guess. */
export function matchCounties<T extends { state: string; county: string }>(
  index: CountyIndex,
  items: T[],
): { found: (T & { id: string })[]; missing: T[] } {
  const found: (T & { id: string })[] = [];
  const missing: T[] = [];
  for (const item of items) {
    const id = findCounty(index, item.state, item.county);
    if (id) found.push({ ...item, id });
    else missing.push(item);
  }
  return { found, missing };
}

