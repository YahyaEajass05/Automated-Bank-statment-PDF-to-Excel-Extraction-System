import type { Metadata } from "next";
import { AppNavbar } from "./components/AppNavbar";
import "./globals.css";

export const metadata: Metadata = {
  title: "Estimate Excel Extraction",
  description:
    "Upload estimate, bank, and finance PDFs and generate an Excel extraction workbook.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body>
        <AppNavbar />
        {children}
      </body>
    </html>
  );
}
