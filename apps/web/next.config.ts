import type { NextConfig } from "next";

function simulatorOrigin(): string {
  const configured = process.env.SIMULATOR_INTERNAL_ORIGIN ?? "http://127.0.0.1:8000";
  const url = new URL(configured);

  if (
    (url.protocol !== "http:" && url.protocol !== "https:") ||
    url.username ||
    url.password ||
    url.pathname !== "/" ||
    url.search ||
    url.hash
  ) {
    throw new Error("SIMULATOR_INTERNAL_ORIGIN must be a credential-free HTTP(S) origin without a path.");
  }
  return url.origin;
}

const nextConfig: NextConfig = {
  async rewrites() {
    return [
      {
        source: "/api/v1/:path*",
        destination: `${simulatorOrigin()}/api/v1/:path*`
      }
    ];
  }
};

export default nextConfig;
