import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "ArmorIQ-mini | Guarded Agent Dashboard",
  description: "Policy guardrails dashboard for MCP-powered AI agents",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
