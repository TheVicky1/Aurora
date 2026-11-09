import type { Metadata } from "next";
import "./styles.css";

export const metadata: Metadata = {
  title: "Aurora | Mission configuration",
  description: "A contract-validated lunar mission configuration prototype by Team Alice in Orbitland."
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
