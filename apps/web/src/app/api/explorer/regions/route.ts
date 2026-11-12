import { NextResponse } from "next/server";
import { LUNAR_REGIONS } from "@/lib/explorer/data";

export async function GET() {
  return NextResponse.json({
    regions: LUNAR_REGIONS,
    count: LUNAR_REGIONS.length,
    crs: "IAU_LUNAR_SOUTH_POLE_POLAR_STEREOGRAPHIC",
    timestamp_utc: new Date().toISOString()
  });
}
