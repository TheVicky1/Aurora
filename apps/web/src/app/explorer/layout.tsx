import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Aurora | Lunar Explorer",
  description: "Explore lunar landing sites, set mission requirements, and compare assessment evidence."
};

export default function ExplorerLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return children;
}
