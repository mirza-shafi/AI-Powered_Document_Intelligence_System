import type { Metadata } from "next";
import { Inter } from "next/font/google";

import { AppLoader, LOADER_TIMEOUT_SCRIPT } from "@/components/shell/app-loader";
import { AppShell } from "@/components/shell/app-shell";
import { SIDEBAR_KEY } from "@/components/shell/nav-items";

import "./globals.css";

const inter = Inter({ subsets: ["latin"], variable: "--font-inter", display: "swap" });

export const metadata: Metadata = {
  title: { default: "Cottage Document Intelligence", template: "%s | Cottage Document Intelligence" },
  description: "Invoice processing, validation, cross-verification and search for Cottage Home Care Services",
};

// Runs before first paint: applies the saved desktop sidebar preference so it never flashes open.
// A fixed string with no user input in it.
const SIDEBAR_SCRIPT = `try{if(localStorage.getItem(${JSON.stringify(SIDEBAR_KEY)})==="closed")document.documentElement.dataset.sidebar="closed"}catch(e){}`;

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    // The inline script may set data-sidebar before React hydrates.
    <html lang="en" data-sidebar="open" className={`${inter.variable} antialiased`} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: SIDEBAR_SCRIPT }} />
        <script dangerouslySetInnerHTML={{ __html: LOADER_TIMEOUT_SCRIPT }} />
        {/* Without JavaScript the loader would never be dismissed. */}
        <noscript>
          <style>{".app-loader{display:none}"}</style>
        </noscript>
      </head>
      <body>
        <AppLoader />
        <a
          href="#main"
          className="sr-only z-[70] focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:rounded-md focus:bg-card focus:px-3 focus:py-2 focus:text-sm focus:shadow-popover"
        >
          Skip to content
        </a>
        <AppShell>{children}</AppShell>
      </body>
    </html>
  );
}
