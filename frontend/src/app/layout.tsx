import type { Metadata } from "next";

import { Sidebar } from "@/components/shell/sidebar";

import "./globals.css";

export const metadata: Metadata = {
  title: "Document Intelligence",
  description: "Invoice processing, validation and search",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="flex min-h-full flex-col">
        <a
          href="#main"
          className="sr-only focus:not-sr-only focus:absolute focus:m-2 focus:rounded focus:bg-background focus:p-2"
        >
          Skip to content
        </a>
        <header className="flex h-12 shrink-0 items-center border-b px-4">
          <span className="text-sm font-semibold">Document Intelligence</span>
        </header>
        <div className="flex flex-1 flex-col md:flex-row">
          <Sidebar />
          <main id="main" className="min-w-0 flex-1 p-4 md:p-6">
            {children}
          </main>
        </div>
      </body>
    </html>
  );
}
