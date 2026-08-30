import Link from "next/link";

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="shell" style={{ position: "relative", minHeight: "100vh", overflowX: "hidden" }}>
      {/* ── Background Sakura Watermarks (Provides texture for frosted glass blur) ── */}
      <img
        src="/sakura-branch.png"
        alt=""
        style={{
          position: "fixed",
          top: "40px",
          left: "-40px",
          width: "820px",
          maxWidth: "65vw",
          objectFit: "contain",
          mixBlendMode: "multiply",
          opacity: 0.88,
          pointerEvents: "none",
          zIndex: 0,
        }}
      />

      <img
        src="/sakura-branch.png"
        alt=""
        style={{
          position: "fixed",
          bottom: "-60px",
          right: "-60px",
          transform: "rotate(180deg) scaleY(-1)",
          width: "880px",
          maxWidth: "70vw",
          objectFit: "contain",
          mixBlendMode: "multiply",
          opacity: 0.75,
          pointerEvents: "none",
          zIndex: 0,
        }}
      />

      {/* ── Editorial Topbar ────────────────────────────────────────── */}
      <header className="topbar" style={{ position: "sticky", top: 0, zIndex: 50 }}>
        <Link href="/" className="topbar-brand" style={{ textDecoration: "none" }}>
          <span className="dot" />
          AgentOS
        </Link>

        <nav style={{ display: "flex", alignItems: "center", gap: 28 }}>
          <Link
            href="/"
            style={{
              fontSize: 13,
              letterSpacing: "0.04em",
              color: "var(--dim)",
              textDecoration: "none",
              fontFamily: "'Inter', sans-serif",
              fontWeight: 500,
              transition: "color 0.15s ease",
            }}
          >
            ← Overview
          </Link>

          <Link
            href="/dashboard"
            style={{
              fontSize: 13,
              letterSpacing: "0.04em",
              color: "var(--sumi)",
              textDecoration: "none",
              fontFamily: "'Inter', sans-serif",
              fontWeight: 600,
            }}
          >
            Systems
          </Link>

          <span
            className="badge badge-dim"
            style={{
              fontFamily: "'JetBrains Mono', monospace",
              fontSize: 11,
              padding: "2px 8px",
            }}
          >
            v0.4.0
          </span>
        </nav>
      </header>

      <main className="main" style={{ position: "relative", zIndex: 10 }}>
        {children}
      </main>
    </div>
  );
}
