import "./styles.css";

export const metadata = {
  title: "Agentic Rental Search Demo",
  description: "Compare rental living conditions from approved listings."
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
