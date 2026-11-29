import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "CoD AI · Design Studio",
  description: "Explore design ideas, build project briefs, and review your work with CoD AI.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className="antialiased">
      <body>{children}</body>
    </html>
  );
}
