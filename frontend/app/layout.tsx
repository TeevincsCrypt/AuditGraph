import type { Metadata } from "next";
import "./globals.css";
import { Shell } from "@/components/shell";

export const metadata: Metadata = {
  title: "AuditGraph — Corporate intelligence & financial risk investigation",
  description: "Connect the facts. Uncover the risks. Graph-based corporate investigation built on HydraDB and SelfGraph.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" className="dark">
      <body>
        <Shell>{children}</Shell>
      </body>
    </html>
  );
}
