import type { Metadata } from "next";
import "bootstrap/dist/css/bootstrap.min.css";

// A SEPARATE root layout: only the monitor routes load Bootstrap, and only the site routes load Tailwind (see src/app/(site)/layout.tsx).
// Moving between the two groups is a full page load, so neither stylesheet can leak into the other.
export const metadata: Metadata = { title: "Sonnet monitor (DEMO / PROVISIONAL)", description: "Channel dock and BOOK rack monitor" };

export default function MonitorRootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" data-bs-theme="dark">
      <body>{children}</body>
    </html>
  );
}
