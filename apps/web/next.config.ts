import type { NextConfig } from "next";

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
      ]
    };
  }
};

export default nextConfig;
