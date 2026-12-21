import type { Metadata } from "next";
import "./globals.css";
import "./workspace-theme.css";
export const metadata: Metadata = {
  title: "LogIT — AI-Powered Observability and Incident Response Platform",
  description: "Real-time incident intelligence and response.",
};
export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
