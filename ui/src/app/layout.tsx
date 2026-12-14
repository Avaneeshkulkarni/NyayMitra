import type { Metadata } from "next";
import type { ReactNode } from "react";
import "./globals.css";

export const metadata: Metadata = {
  title: "NyayaMitra — Legal AI Workflow & Research Platform",
  description:
    "Grounded Indian legal research, case workflow hub, multi-sector compliance, and smart redlining. Informational only. Not legal advice.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body>{children}</body>
    </html>
  );
}
