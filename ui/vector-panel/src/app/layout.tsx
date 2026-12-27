import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Smart Assistant Vector Panel",
  description: "Manage documents and text for Smart Assistant",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
