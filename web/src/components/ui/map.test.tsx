import { readFileSync } from "node:fs";
import { join } from "node:path";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { geoAlbersUsa, geoPath } from "d3-geo";
import type { FeatureCollection } from "geojson";
import { feature } from "topojson-client";
import type { GeometryCollection, Topology } from "topojson-specification";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { MAP_INK } from "@/components/ui/chart";
import { drawingScale, UsMap, type MapPlace } from "@/components/ui/map";

const ATLAS = readFileSync(join(__dirname, "../../assets/maps/us-counties-10m.json"), "utf8");

/** A state's outline on the drawing, projected as the map projects it, by its FIPS code. */
function drawnBounds(fips: string) {
  const atlas = JSON.parse(ATLAS) as Topology<{ states: GeometryCollection; nation: GeometryCollection }>;
  const nation = feature(atlas, atlas.objects.nation) as unknown as FeatureCollection;
  const states = feature(atlas, atlas.objects.states) as unknown as FeatureCollection;
  const path = geoPath(geoAlbersUsa().fitExtent([[24, 24], [975 - 24, 610 - 24]], nation));
  return path.bounds(states.features.find((f) => String(f.id) === fips)!);
}
const WHOLE = "0.0 0.0 975.0 610.0";
const DES_MOINES: MapPlace = { id: "p1", mark: "1", label: "Premises 1: Des Moines IA", latitude: 41.59, longitude: -93.62 };

beforeEach(() => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response(ATLAS, { status: 200 })),
  );
});

function wrap(children: ReactNode) {
  return render(<QueryClientProvider client={new QueryClient()}>{children}</QueryClientProvider>);
}

async function map(label: string) {
  const svg = await screen.findByRole("img", { name: label });
  return () => svg.getAttribute("viewBox");
}

describe("UsMap", () => {
  it("zooms out about its centre, reaches the whole country, and comes back to the places", async () => {
    const user = userEvent.setup();
    wrap(<UsMap label="Premises" places={[DES_MOINES]} zoomable backWords="Back to the premises" startWords="The premises" />);
    const viewBox = await map("Premises");
    const start = viewBox();
    expect(start).not.toBe(WHOLE);
    // The chooser names the place it starts on; the button names the way back to it.
    const show = screen.getByRole("combobox", { name: "Show" }) as HTMLSelectElement;
    expect([...show.options].map((o) => o.text).slice(0, 2)).toEqual(["The premises", "Whole country"]);
    const width = (box: string | null) => Number(box!.split(" ")[2]);

    await user.click(screen.getByRole("button", { name: "Zoom out" }));
    expect(viewBox()).not.toBe(start);
    expect(width(viewBox())).toBeGreaterThan(width(start));

    await user.click(screen.getByRole("button", { name: "Whole country" }));
    expect(viewBox()).toBe(WHOLE);
    expect(screen.getByRole("button", { name: "Zoom out" })).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Whole country" })).toBeNull();

    expect(show.value).toBe("whole");

    await user.click(screen.getByRole("button", { name: "Back to the premises" }));
    expect(viewBox()).toBe(start);
    expect(show.value).toBe("");
  });

  it("names the places it starts on by default", async () => {
    wrap(<UsMap label="Places" places={[DES_MOINES]} zoomable />);
    await map("Places");
    const show = screen.getByRole("combobox", { name: "Show" }) as HTMLSelectElement;
    expect(show.options[0]!.text).toBe("The places");
  });

  it("zooms in to a floor and then stops", async () => {
    const user = userEvent.setup();
    wrap(<UsMap label="Premises" places={[DES_MOINES]} zoomable />);
    const viewBox = await map("Premises");
    const zoomIn = screen.getByRole("button", { name: "Zoom in" });
    while (!(zoomIn as HTMLButtonElement).disabled) await user.click(zoomIn);
    expect(Number(viewBox()!.split(" ")[2])).toBeCloseTo(975 * 0.12, 0);
    expect(screen.getByRole("button", { name: "Zoom out" })).toBeEnabled();
  });

  it("starts on the whole country with nothing to widen when asked for it", async () => {
    wrap(<UsMap label="Book" places={[DES_MOINES]} whole zoomable />);
    const viewBox = await map("Book");
    expect(viewBox()).toBe(WHOLE);
    expect(screen.getByRole("button", { name: "Zoom out" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Whole country" })).toBeDisabled();
  });

  it("names the states, shades the ones asked for and says so under the map", async () => {
    wrap(
      <UsMap
        label="Premises"
        places={[DES_MOINES]}
        stateNames
        shaded={{ IA: 1 }}
        note="States holding premises are shaded."
      />,
    );
    const svg = await screen.findByRole("img", { name: "Premises" });
    const names = [...svg.querySelectorAll("text")].map((t) => t.textContent);
    expect(names).toContain("IA");
    expect(names).toContain("NE");
    expect(svg.querySelectorAll(`path.${MAP_INK.step[1]}`)).toHaveLength(1);
    expect(screen.getByText(/States holding premises are shaded\./)).toBeInTheDocument();
    await waitFor(() => expect(screen.getByText("Premises 1: Des Moines IA", { selector: "li" })).toBeInTheDocument());
  });

  it("draws no zoom controls unless asked", async () => {
    wrap(<UsMap label="Premises" places={[DES_MOINES]} />);
    await map("Premises");
    expect(screen.queryByRole("button", { name: "Zoom out" })).toBeNull();
  });
});

describe("UsMap's counties and words", () => {
  it("draws county lines only in the states asked, and darkens the county holding each place", async () => {
    wrap(
      <UsMap label="Premises" places={[DES_MOINES]} stateNames shaded={{ IA: 1 }} countyLinesIn={["IA"]} placeCountyStep={3} />,
    );
    const svg = await screen.findByRole("img", { name: "Premises" });
    expect(svg.querySelectorAll(`path.${MAP_INK.county}`)).toHaveLength(1);
    expect(svg.querySelectorAll(`path.${MAP_INK.step[3]}`)).toHaveLength(1);
    expect(svg.querySelector("g > title")?.textContent).toBe("Premises 1: Des Moines IA; county: Polk");
  });

  it("draws no county line at all unless asked", async () => {
    wrap(<UsMap label="Book" places={[DES_MOINES]} whole shaded={{ IA: 1 }} />);
    const svg = await screen.findByRole("img", { name: "Book" });
    expect(svg.querySelectorAll(`path.${MAP_INK.county}`)).toHaveLength(0);
  });

  it("writes a state's code alone on a narrow map, and its figure under it on a wide one", async () => {
    let width = 400;
    vi.stubGlobal(
      "ResizeObserver",
      class {
        constructor(private readonly report: ResizeObserverCallback) {}
        observe() {
          this.report([{ contentRect: { width, height: (width * 610) / 975 } } as ResizeObserverEntry], this as unknown as ResizeObserver);
        }
        disconnect() {}
      },
    );
    const iowa: MapPlace = { ...DES_MOINES, mark: "IA", detail: "$4M" };
    const shown = wrap(<UsMap label="Narrow" places={[iowa]} whole dots={false} />);
    let svg = await screen.findByRole("img", { name: "Narrow" });
    expect(svg.querySelector("g > text")?.textContent).toBe("IA");
    shown.unmount();
    width = 1000;
    wrap(<UsMap label="Wide" places={[iowa]} whole dots={false} />);
    svg = await screen.findByRole("img", { name: "Wide" });
    expect(svg.querySelector("g > text")?.textContent).toBe("IA$4M");
    // The words keep their size on screen: scaled by the drawing's width over the shown width.
    expect(svg.querySelector("g[transform]")?.getAttribute("transform")).toContain("scale(0.9750)");
    vi.unstubAllGlobals();
  });
});

describe("UsMap's chooser of where to look", () => {
  it("fits the view to a chosen state, zooms from there, and returns to its first entry on the whole country", async () => {
    const user = userEvent.setup();
    wrap(<UsMap label="Book" places={[]} whole shaded={{ IA: 1, TX: 3 }} zoomable backWords="Back to the whole country" />);
    const svg = await screen.findByRole("img", { name: "Book" });
    const box = () => svg.getAttribute("viewBox")!.split(" ").map(Number) as [number, number, number, number];
    const show = screen.getByRole("combobox", { name: "Show" });
    expect([...(show as HTMLSelectElement).options].map((o) => o.text)).toEqual(["Whole country", "Iowa", "Texas"]);

    await user.selectOptions(show, "IA");
    const [x, y, w, h] = box();
    expect((show as HTMLSelectElement).value).toBe("IA");
    // Iowa's outline as the map draws it: the view holds it, with little more around it.
    const [[x0, y0], [x1, y1]] = drawnBounds("19");
    expect(x).toBeLessThanOrEqual(x0);
    expect(y).toBeLessThanOrEqual(y0);
    expect(x + w).toBeGreaterThanOrEqual(x1);
    expect(y + h).toBeGreaterThanOrEqual(y1);
    expect(w).toBeLessThan((x1 - x0) * 1.5);

    await user.click(screen.getByRole("button", { name: "Zoom in" }));
    expect(box()[2]).toBeLessThan(w);
    expect((show as HTMLSelectElement).value).toBe("IA");

    await user.click(screen.getByRole("button", { name: "Back to the whole country" }));
    expect(svg.getAttribute("viewBox")).toBe(WHOLE);
    expect((show as HTMLSelectElement).value).toBe("");
  });
});

describe("the words' size on screen", () => {
  function boxed(width: number, height: number) {
    vi.stubGlobal(
      "ResizeObserver",
      class {
        constructor(private readonly report: ResizeObserverCallback) {}
        observe() {
          this.report([{ contentRect: { width, height } } as ResizeObserverEntry], this as unknown as ResizeObserver);
        }
        disconnect() {}
      },
    );
  }
  const iowa: MapPlace = { ...DES_MOINES, mark: "IA", detail: "$4M" };

  it("follows the height in a wide box capped in height, and the width in a tall one", () => {
    expect(drawingScale({ w: 2000, h: 630 }, { w: 975, h: 610 })).toBeCloseTo(630 / 610);
    expect(drawingScale({ w: 600, h: 900 }, { w: 975, h: 610 })).toBeCloseTo(600 / 975);
  });

  it("scales the words by the height of a 2000 by 630 box", async () => {
    boxed(2000, 630);
    wrap(<UsMap label="Wide" places={[iowa]} whole dots={false} />);
    const svg = await screen.findByRole("img", { name: "Wide" });
    expect(svg.querySelector("g[transform]")?.getAttribute("transform")).toContain(`scale(${(610 / 630).toFixed(4)})`);
    expect(svg.querySelector("g > text")?.textContent).toBe("IA$4M");
    vi.unstubAllGlobals();
  });

  it("scales the words by the width of a 600 by 900 box", async () => {
    boxed(600, 900);
    wrap(<UsMap label="Tall" places={[iowa]} whole dots={false} />);
    const svg = await screen.findByRole("img", { name: "Tall" });
    expect(svg.querySelector("g[transform]")?.getAttribute("transform")).toContain(`scale(${(975 / 600).toFixed(4)})`);
    vi.unstubAllGlobals();
  });

  it("writes the code alone when the drawing itself is narrow, though its box is wide", async () => {
    boxed(2000, 300);
    wrap(<UsMap label="Short" places={[iowa]} whole dots={false} />);
    const svg = await screen.findByRole("img", { name: "Short" });
    expect(svg.querySelector("g > text")?.textContent).toBe("IA");
    vi.unstubAllGlobals();
  });
});
