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

const MARKETING_MODULES = [
  "loader",
  "navigation",
  "camera-rig",
  "starfield",
  "lunar-lod-shader",
  "lunar-orbiter",
  "tagline-overlay",
  "moon-scene",
  "contact-scene"
];

const nextConfig: NextConfig = {
  async rewrites() {
    return {
      beforeFiles: [
        {
          source: "/",
          destination: "/marketing/index.html"
        },
        {
          source: "/about",
          destination: "/marketing/about.html"
        },
        {
          source: "/pricing",
          destination: "/marketing/pricing.html"
        },
        {
          source: "/contact",
          destination: "/marketing/contact.html"
        },
        {
          source: "/privacy-policy",
          destination: "/marketing/privacy-policy.html"
        },
        {
          source: "/privacy",
          destination: "/marketing/privacy-policy.html"
        },
        {
          source: "/styles.css",
          destination: "/marketing/styles.css"
        },
        ...MARKETING_MODULES.map((name) => ({
          source: `/${name}.js`,
          destination: `/marketing/${name}.js`
        })),
        {
          source: "/public/:path*",
          destination: "/marketing/public/:path*"
        },
        {
          source: "/fonts/:path*",
          destination: "/marketing/public/fonts/:path*"
        }
      ],
      afterFiles: [
        {
          source: "/api/v1/:path*",
          destination: `${simulatorOrigin()}/api/v1/:path*`
        }
      ]
    };
  }
};

export default nextConfig;
