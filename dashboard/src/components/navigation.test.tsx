// Route identity and keyboard focus during navigation. Regression tests for three findings of the scripted keyboard check
// (docs/ACCESSIBILITY.md): shared page titles, focus lost after a phone-menu link, Escape not closing the menu.
// These tests check titles and where focus goes. They do not show what a screen reader announces; that needs a real screen reader.
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import { DataProvider } from "../data";
import { PAGE_ROUTES, PAGE_STATES } from "../routes";
import { APP_TITLE, ROUTE_TITLES, routeTitle } from "../lib/routeTitles";
import { capabilities, dataFetch } from "../lib/testData";

const has = capabilities();   // the public snapshot has no orders file, so the two orders-page interaction tests below are skipped there

beforeAll(() => {
  vi.stubGlobal("fetch", dataFetch());
});
afterEach(() => {
  cleanup();
  document.title = "";
});

function app(path: string) {
  const view = render(
    <DataProvider>
      <MemoryRouter initialEntries={[path]}>
        <AppRoutes />
      </MemoryRouter>
    </DataProvider>,
  );
  return view;
}
const heading = () => document.querySelector("main h1") as HTMLElement;
const desktopLink = (name: string) => within(document.querySelector("aside") as HTMLElement).getByRole("link", { name });

describe("route titles", () => {
  it("every page in the route inventory has a title, and no two pages share one", () => {
    expect(PAGE_ROUTES.length).toBeGreaterThanOrEqual(10);
    for (const route of PAGE_ROUTES) expect(ROUTE_TITLES[route], route).toBeTruthy();
    const titles = PAGE_ROUTES.map((r) => routeTitle(r));
    expect(new Set(titles).size).toBe(PAGE_ROUTES.length);
    expect(Object.keys(ROUTE_TITLES).sort()).toEqual([...PAGE_ROUTES].sort());
    for (const t of titles) expect(t.endsWith(` - ${APP_TITLE}`)).toBe(true);
  });

  it("a view behind a button on a listed page has its own title, and no two states share one", () => {
    const titles = [routeTitle("/experiments"), routeTitle("/experiments", null, "?view=historical"), routeTitle("/experiments", null, "?view=lab")];
    expect(new Set(titles).size).toBe(3);
    expect(titles[1]).toBe(`ML experiments: Historical experiments - ${APP_TITLE}`);
    expect(routeTitle("/experiments", null, "?view=nonsense")).toBe(titles[0]);
    for (const state of PAGE_STATES) {
      const [path, query] = state.split("?");
      expect(routeTitle(path, null, `?${query}`), state).not.toBe(routeTitle(path));
    }
  });

  it("changing the experiments view updates the document title and keeps focus on the button", async () => {
    app("/experiments");
    await waitFor(() => expect(heading()).not.toBeNull());
    await waitFor(() => expect(document.title).toBe(`ML experiments - ${APP_TITLE}`));   // the title is set in an effect that can flush just after the heading appears
    const button = screen.getByRole("button", { name: "Leakage and robustness lab" });
    button.focus();
    fireEvent.click(button);
    await waitFor(() => expect(document.title).toBe(`ML experiments: Leakage and robustness lab - ${APP_TITLE}`));
    expect(document.activeElement).toBe(button);
  });

  it("a page outside the inventory takes its own heading, and an unknown path with no heading falls back to the app name", () => {
    expect(routeTitle("/regions/gujarat", "Gujarat")).toBe(`Gujarat - ${APP_TITLE}`);
    expect(routeTitle("/nowhere", "Page not found")).toBe(`Page not found - ${APP_TITLE}`);
    expect(routeTitle("/nowhere", null)).toBe(APP_TITLE);
    expect(routeTitle("/reliability/")).toBe(routeTitle("/reliability"));
  });

  it("the open page's document title is its own, on first load and after each route change", async () => {
    app("/lookup");
    await waitFor(() => expect(heading()).not.toBeNull());
    await waitFor(() => expect(document.title).toBe(`Precedent lookup - ${APP_TITLE}`));
    fireEvent.click(desktopLink("Method and limits"));
    await waitFor(() => expect(document.title).toBe(`Method and limits - ${APP_TITLE}`));
  });
});

describe("focus after a route change", () => {
  it("does not take focus on the first paint", async () => {
    app("/reliability");
    await waitFor(() => expect(heading()).not.toBeNull());
    expect(document.activeElement).toBe(document.body);
  });

  it("moves focus to the destination's main heading when a navigation link is activated", async () => {
    app("/");
    await waitFor(() => expect(heading()).not.toBeNull());
    const link = desktopLink("Reliability");
    link.focus();
    fireEvent.click(link);
    await waitFor(() => expect(heading().textContent).toBe("Reliability"));
    expect(document.activeElement).toBe(heading());
    expect(heading().getAttribute("tabindex")).toBe("-1");
  });

  it("also moves focus to the heading when the link points at the page that is already open", async () => {
    app("/method");
    await waitFor(() => expect(heading()).not.toBeNull());
    const link = desktopLink("Method and limits");
    link.focus();
    fireEvent.click(link);
    await waitFor(() => expect(document.activeElement).toBe(heading()));
  });
});

describe("phone menu", () => {
  const openMenu = () => {
    const button = screen.getByRole("button", { name: "Open menu" });
    fireEvent.click(button);
    return button;
  };

  it("Escape closes the open menu and returns focus to the button that opened it", async () => {
    app("/");
    await waitFor(() => expect(heading()).not.toBeNull());
    const button = openMenu();
    expect(document.getElementById("mobile-nav")).not.toBeNull();
    (document.querySelector("#mobile-nav a") as HTMLElement).focus();
    fireEvent.keyDown(document.activeElement as HTMLElement, { key: "Escape" });
    expect(document.getElementById("mobile-nav")).toBeNull();
    expect(button).toHaveAttribute("aria-expanded", "false");
    expect(document.activeElement).toBe(button);
  });

  it("Escape with the menu shut does nothing to focus", async () => {
    app("/");
    await waitFor(() => expect(heading()).not.toBeNull());
    const select = document.createElement("button");
    document.body.appendChild(select);
    select.focus();
    fireEvent.keyDown(select, { key: "Escape" });
    expect(document.activeElement).toBe(select);
    select.remove();
  });

  it("activating a menu link closes the menu and puts focus on the new page's heading, not on the document", async () => {
    app("/");
    await waitFor(() => expect(heading()).not.toBeNull());
    openMenu();
    const link = within(document.getElementById("mobile-nav") as HTMLElement).getByRole("link", { name: "Regions" });
    link.focus();
    fireEvent.click(link);
    await waitFor(() => expect(heading().textContent).toBe("Regions"));
    expect(document.getElementById("mobile-nav")).toBeNull();
    expect(document.activeElement).toBe(heading());
    expect(document.activeElement).not.toBe(document.body);
  });
});

describe("local interactions keep their own focus", () => {
  it.skipIf(!has.orders)("changing a filter does not move focus or change the title", async () => {
    app("/orders");
    await waitFor(() => expect(screen.getByRole("button", { name: /Next/ })).toBeInTheDocument());
    const title = document.title;
    const select = screen.getAllByRole("combobox")[0] as HTMLSelectElement;
    select.focus();
    const other = Array.from(select.options).find((o) => o.value !== select.value) as HTMLOptionElement;
    fireEvent.change(select, { target: { value: other.value } });
    expect(document.activeElement).toBe(select);
    expect(document.title).toBe(title);
  });

  it.skipIf(!has.orders)("paging keeps focus on the paging button", async () => {
    app("/orders");
    const next = await screen.findByRole("button", { name: /Next/ });
    next.focus();
    fireEvent.click(next);
    expect(document.activeElement).toBe(next);
    expect(document.activeElement).not.toBe(heading());
  });

  it("expanding a details element keeps focus on its summary", async () => {
    app("/similar");
    await waitFor(() => expect(heading()).not.toBeNull());
    const summary = document.querySelector("main details > summary") as HTMLElement;
    summary.focus();
    fireEvent.click(summary);
    expect(document.activeElement).toBe(summary);
  });

  it("changing the picked case on the similar-cases page keeps focus on the select", async () => {
    app("/similar");
    await waitFor(() => expect(heading()).not.toBeNull());
    const select = screen.getAllByRole("combobox")[0] as HTMLSelectElement;
    select.focus();
    const other = Array.from(select.options).find((o) => o.value !== select.value) as HTMLOptionElement;
    fireEvent.change(select, { target: { value: other.value } });
    expect(document.activeElement).toBe(select);
  });
});
