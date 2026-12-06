import type { NextConfig } from "next";

/** Where the AccessLayer API runs, as this server reaches it. */
const API_URL = (process.env.API_URL ?? "http://localhost:8000").replace(/\/$/, "");

const nextConfig: NextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  // The end-to-end tests run their own server beside `make dev`; Next allows
  // only one dev server per build folder, so they get a separate one.
  distDir: process.env.NEXT_DIST_DIR || ".next",
  // The browser reaches the API through this site (/api/...), so the sign-in
  // cookie belongs to this site and is sent with every request and image.
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${API_URL}/:path*` }];
  },
};

export default nextConfig;
