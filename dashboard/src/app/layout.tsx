import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Agent PDP | Guarded agent console",
  description: "Policy decision point for MCP tool calls",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
