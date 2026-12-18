import "./globals.css";
export const metadata = {
  title: "SentinelAI – Security & Compliance Intelligence Platform",
  description: "Evidence-backed security assessments and independent review",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
