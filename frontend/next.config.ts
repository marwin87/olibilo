import type { NextConfig } from "next";

// scripts/build_desktop.py: a static export served by the Python backend.
const desktop = process.env.DESKTOP_BUILD === "1";

async function headers() {
  return [
    {
      source: "/sw.js",
      headers: [
        {
          key: "Content-Type",
          value: "application/javascript; charset=utf-8",
        },
        {
          key: "Cache-Control",
          value: "no-cache, no-store, must-revalidate",
        },
      ],
    },
  ];
}

const nextConfig: NextConfig = {
  output: desktop ? "export" : "standalone",
  images: { unoptimized: true },
  // A static export has no server to set headers; backend/app/desktop/web.py does that.
  ...(desktop ? {} : { headers }),
};

export default nextConfig;
