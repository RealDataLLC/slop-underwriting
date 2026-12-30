import type { Metadata } from "next";
import { Analytics } from "@vercel/analytics/next";
import { Toaster } from "sonner";
import { AuthGate } from "@/components/auth/auth-gate";
import "./globals.css";

export const metadata: Metadata = {
  title: "Slop — CRE Underwriting",
  description: "AI-powered commercial real estate underwriting platform",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body className="antialiased">
        <div className="min-h-screen flex flex-col">
          <AuthGate>{children}</AuthGate>
        </div>
        <Toaster position="bottom-right" richColors />
        <Analytics />
      </body>
    </html>
  );
}
