import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import MissionConfigurationPage from "@/app/planner/page";

const capabilities = {
  coordinate_validation: true,
  utc_validation: true,
  spice_ephemeris: false,
  terrain_horizon: false,
  reason: "No verified SPICE kernel manifest or terrain dataset is configured."
};

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("MissionConfigurationPage", () => {
  it("shows API-backed capability limits and truthful typed unavailability after submit", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.endsWith("/capabilities")) {
        return new Response(JSON.stringify(capabilities), { status: 200 });
      }
      return new Response(JSON.stringify({
        detail: {
          code: "capability_unavailable",
          message: "Simulation requires verified dependencies.",
          request_coordinate: { latitude_deg: -89.5, longitude_deg: 45, elevation_datum_m: null, height_m: 0, frame: "MOON_ME" }
        }
      }), { status: 503 });
    }));

    const user = userEvent.setup();
    render(<MissionConfigurationPage />);

    expect(await screen.findByText("SPICE ephemeris: unavailable")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Validate and request simulation" }));

    await waitFor(() => expect(screen.getByRole("heading", { name: "Scientific calculation unavailable" })).toBeTruthy());
    expect(screen.getByText(/No simulation result was calculated/)).toBeTruthy();
  });

  it("does not submit an out-of-range coordinate", async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify(capabilities), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);

    const user = userEvent.setup();
    render(<MissionConfigurationPage />);
    await screen.findByText("SPICE ephemeris: unavailable");

    const latitude = screen.getByLabelText("Planetocentric latitude (degrees)");
    await user.clear(latitude);
    await user.type(latitude, "91");
    await user.click(screen.getByRole("button", { name: "Validate and request simulation" }));

    expect(fetchMock).toHaveBeenCalledTimes(1);
  });
});

