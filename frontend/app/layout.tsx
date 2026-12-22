import type { Metadata } from "next";
import { Providers } from "./providers";
import "./globals.css";
import "./landing.css";
import "./workspace.css";

export const metadata: Metadata = {
  title: "Maiexis AI",
  description: "A Socratic AI learning companion that helps you think through questions and discover answers for yourself.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
