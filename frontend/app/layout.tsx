import type { Metadata } from "next";
import "@fontsource-variable/plus-jakarta-sans/wght.css";
import "./globals.css";

export const metadata: Metadata = {
  title: "AuditGraph — Corporate intelligence & financial risk investigation",
  description: "Connect the facts. Uncover the risks. Graph-based corporate investigation built on HydraDB and SelfGraph.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
