import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Fund Charts QA",
  description: "Premium chart verification dashboard for the Unified Funds API",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
