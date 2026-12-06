import type { Metadata, Viewport } from "next";
import "./styles.css";
export const metadata: Metadata = { title: "Daymark — Make room for what matters", description: "Your personal smart planner and reminder space.", manifest: "/manifest.webmanifest" };
export const viewport: Viewport = { themeColor: "#f6f7f9", width: "device-width", initialScale: 1 };
export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) { return <html lang="en"><body>{children}</body></html>; }
