import { fireEvent, render, screen } from "@testing-library/react";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";

const data = JSON.parse(readFileSync(resolve(__dirname, "../public/data/results.json"), "utf8"));

afterEach(() => vi.unstubAllGlobals());

const serve = (status: number, body: unknown) =>
  vi.stubGlobal("fetch", vi.fn(async () => ({ ok: status < 400, status, json: async () => body })));

describe("dashboard", () => {
  it("draws one incident three ways and switches the incident", async () => {
    serve(200, data);
    render(<App />);
    expect(await screen.findByRole("list", { name: /^Platform: what happened/ })).toBeTruthy();
    expect(screen.getByRole("list", { name: /^On-call people only: what happened/ })).toBeTruthy();
    fireEvent.click(screen.getByRole("radio", { name: "Retry storm" }));
    expect(await screen.findByText(/Scaling makes it worse/)).toBeTruthy();
  });

  it("compares every design, switches the measure and shows autonomy and pass^k", async () => {
    serve(200, data);
    render(<App />);
    await screen.findByRole("list", { name: /User-impact minutes by design/ });
    expect(screen.getAllByRole("button", { pressed: false }).length).toBe(data.designs.length - 1);
    fireEvent.click(screen.getByRole("radio", { name: "Harmful changes" }));
    expect(screen.getByRole("list", { name: /Harmful changes by design/ })).toBeTruthy();
    fireEvent.click(screen.getByRole("radio", { name: "From day one" }));
    expect(screen.getAllByRole("listitem", { name: /^Week 1:/ }).length).toBe(1);
    expect(screen.getByRole("list", { name: /pass\^k and pass@k/ }).children.length).toBe(data.bench.length);
  });

  it("says what to run when there are no results, and offers a retry on errors", async () => {
    serve(404, {});
    const { unmount } = render(<App />);
    expect(await screen.findByText("No results yet")).toBeTruthy();
    unmount();
    serve(500, {});
    render(<App />);
    expect(await screen.findByRole("alert")).toBeTruthy();
  });
});
