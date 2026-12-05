import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  // The end-to-end tests run their own server beside `make dev`; Next allows
  // only one dev server per build folder, so they get a separate one.
  distDir: process.env.NEXT_DIST_DIR || ".next",
};

export default nextConfig;
