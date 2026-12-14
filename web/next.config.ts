import type { NextConfig } from "next";

// Where the FastAPI backend listens. The browser only ever talks to this app's own origin; /api/* is
// forwarded here, so there is no CORS to configure. WebSockets are not proxied by Next: in production
// the tunnel/reverse proxy sends /ws/* straight to the backend, and in local dev the app connects to the
// backend's port directly (see src/lib/ws.ts).
const backend = process.env.BACKEND_URL ?? "http://127.0.0.1:8000";

// On Vercel (docs/deployment.md step 9) the backend is a separate server, and both of these must point at
// it. Without them the build would succeed and every API call / live update would silently go nowhere.
if (process.env.VERCEL) {
  for (const name of ["BACKEND_URL", "NEXT_PUBLIC_WS_ORIGIN"]) {
    if (!process.env[name]) throw new Error(`${name} must be set in the Vercel project (see docs/deployment.md)`);
  }
}

const nextConfig: NextConfig = {
  // The repo root also has a package.json (the one-command runner), so say which folder is this app's
  // root instead of letting Next guess between the two lockfiles.
  turbopack: { root: process.cwd() },
  // The old "choose your name" pages (they listed everyone) are gone; links to them now sign in.
  async redirects() {
    return [{ source: "/who/:role", destination: "/login", permanent: false }];
  },
  async rewrites() {
    return [
      { source: "/api/:path*", destination: `${backend}/api/:path*` },
      { source: "/health", destination: `${backend}/health` },
    ];
  },
  // The tunnel hostname loads this app (and its dev assets) from another origin.
  allowedDevOrigins: ["test-voicemitra.apoorvm.com"],
};

export default nextConfig;
