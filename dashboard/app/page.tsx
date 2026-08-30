"use client";

import { useEffect, useState } from "react";
import Link from "next/link";

export default function LandingPage() {
  const [showPilotModal, setShowPilotModal] = useState(false);
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [company, setCompany] = useState("");
  const [useCase, setUseCase] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [submitted, setSubmitted] = useState(false);

  const handlePilotSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!email || !email.includes("@")) {
      setSubmitError("Please enter a valid email address.");
      return;
    }
    setSubmitting(true);
    setSubmitError(null);
    try {
      const res = await fetch("/api/pilot-lead", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          email: email.trim(),
          name: name.trim() || undefined,
          company: company.trim() || undefined,
          use_case: useCase.trim() || undefined,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.error || "Failed to submit request.");
      }
      setSubmitted(true);
    } catch (err: unknown) {
      setSubmitError(err instanceof Error ? err.message : "Submission failed. Please try again.");
    } finally {
      setSubmitting(false);
    }
  };

  // Scroll reveal observer
  useEffect(() => {
    const observerOptions = {
      root: null,
      rootMargin: "0px",
      threshold: 0.15,
    };

    const observer = new IntersectionObserver((entries, obs) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add("is-visible");
          obs.unobserve(entry.target);
        }
      });
    }, observerOptions);

    const sections = document.querySelectorAll(".reveal-section");
    sections.forEach((s) => observer.observe(s));

    return () => {
      sections.forEach((s) => observer.unobserve(s));
    };
  }, []);

  // Sakura petal particle system
  useEffect(() => {
    if (typeof window === "undefined") return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

    const container = document.getElementById("petal-container");
    if (!container) return;

    let active = true;

    function createPetal() {
      if (!active || !container) return;
      const petal = document.createElement("div");
      petal.classList.add("petal");

      const startX = Math.random() * window.innerWidth;
      const duration = Math.random() * 6 + 10;
      const delay = Math.random() * 4;
      const scale = Math.random() * 0.5 + 0.5;

      petal.style.left = `${startX}px`;
      petal.style.animationDuration = `${duration}s`;
      petal.style.animationDelay = `${delay}s`;
      petal.style.transform = `scale(${scale})`;

      container.appendChild(petal);

      setTimeout(() => {
        if (petal && petal.parentNode) {
          petal.parentNode.removeChild(petal);
        }
      }, (duration + delay) * 1000);
    }

    const interval = setInterval(() => {
      if (document.querySelectorAll(".petal").length < 8) {
        createPetal();
      }
    }, 3000);

    for (let i = 0; i < 3; i++) {
      setTimeout(createPetal, i * 900);
    }

    return () => {
      active = false;
      clearInterval(interval);
    };
  }, []);

  return (
    <div className="editorial-landing">
      <div id="petal-container" />

      {/* ── Top Navigation Bar ────────────────────────────────────────── */}
      <nav
        style={{
          width: "100%",
          position: "relative",
          zIndex: 50,
          background: "transparent",
        }}
      >
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            maxWidth: 1400,
            margin: "0 auto",
            padding: "36px 64px",
          }}
        >
          <Link
            href="/"
            className="font-display"
            style={{
              fontSize: 26,
              letterSpacing: "0.18em",
              color: "#1C1B1A",
              fontWeight: 400,
              textDecoration: "none",
            }}
          >
            AgentOS
          </Link>

          <div style={{ display: "flex", gap: 36, alignItems: "center" }}>
            <Link
              href="/dashboard"
              className="font-body"
              style={{
                fontSize: 14,
                letterSpacing: "0.08em",
                color: "#4a4640",
                textDecoration: "none",
                fontWeight: 500,
                transition: "color .3s ease",
              }}
              onMouseEnter={(e) => ((e.currentTarget as HTMLElement).style.color = "#1C1B1A")}
              onMouseLeave={(e) => ((e.currentTarget as HTMLElement).style.color = "#4a4640")}
            >
              Systems
            </Link>

            <Link
              href="/dashboard"
              className="font-body"
              style={{
                fontSize: 14,
                letterSpacing: "0.08em",
                color: "#4a4640",
                textDecoration: "none",
                fontWeight: 500,
                transition: "color .3s ease",
              }}
              onMouseEnter={(e) => ((e.currentTarget as HTMLElement).style.color = "#1C1B1A")}
              onMouseLeave={(e) => ((e.currentTarget as HTMLElement).style.color = "#4a4640")}
            >
              Dashboard
            </Link>

            <button
              onClick={() => setShowPilotModal(true)}
              className="font-body btn-hover"
              style={{
                fontSize: 14,
                letterSpacing: "0.08em",
                color: "#1C1B1A",
                background: "transparent",
                border: "none",
                cursor: "pointer",
                fontWeight: 500,
                transition: "color .3s ease",
              }}
            >
              Connect
            </button>
          </div>
        </div>
      </nav>

      {/* ── Main Content Canvas ───────────────────────────────────────── */}
      <main style={{ maxWidth: 1400, margin: "0 auto", padding: "0 64px", overflow: "hidden" }}>
        
        {/* ── Hero Section (Matching Image 1 Exactly) ─────────────────── */}
        <section
          style={{
            position: "relative",
            minHeight: "82vh",
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            justifyContent: "center",
            padding: "80px 0 100px",
          }}
        >
          {/* Sakura Branch Background Image extending from the left */}
          <img
            src="/sakura-branch.png"
            alt="Sakura Branch"
            className="sakura-drift"
            style={{
              position: "absolute",
              left: "-30px",
              top: "45%",
              transform: "translateY(-50%)",
              width: "clamp(550px, 60vw, 920px)",
              maxWidth: "95%",
              objectFit: "contain",
              mixBlendMode: "multiply",
              pointerEvents: "none",
              zIndex: 1,
              opacity: 0.95,
            }}
          />

          {/* Centered Frosted Glass Card */}
          <div
            style={{
              position: "relative",
              zIndex: 10,
              maxWidth: 620,
              width: "100%",
              textAlign: "center",
              background: "rgba(255, 255, 255, 0.45)",
              backdropFilter: "blur(14px)",
              WebkitBackdropFilter: "blur(14px)",
              padding: "52px 48px",
              borderRadius: 10,
              border: "1px solid rgba(255, 255, 255, 0.75)",
              boxShadow: "0 10px 40px rgba(28, 27, 26, 0.04)",
            }}
          >
            <h1
              className="font-display hero-entrance"
              style={{
                fontSize: "clamp(34px, 4.5vw, 44px)",
                lineHeight: 1.25,
                letterSpacing: "0.02em",
                color: "#1C1B1A",
                fontWeight: 400,
                marginBottom: 20,
              }}
            >
              Your agent runs.
              <br />
              Nothing burns.
            </h1>

            <p
              className="font-body hero-entrance"
              style={{
                fontSize: 15,
                lineHeight: 1.65,
                color: "#1C1B1A",
                maxWidth: 440,
                margin: "0 auto 32px",
                fontWeight: 300,
              }}
            >
              One line to stop runaway costs and infinite loops before they happen.
            </p>

            <div className="hero-entrance" style={{ display: "flex", justifyContent: "center" }}>
              <button
                onClick={() => setShowPilotModal(true)}
                className="font-body btn-hover"
                style={{
                  border: "1px solid #1C1B1A",
                  color: "#1C1B1A",
                  backgroundColor: "rgba(255, 255, 255, 0.2)",
                  padding: "10px 24px",
                  fontSize: 13,
                  letterSpacing: "0.08em",
                  fontWeight: 500,
                  cursor: "pointer",
                  borderRadius: 2,
                }}
                onMouseEnter={(e) => {
                  e.currentTarget.style.backgroundColor = "#1C1B1A";
                  e.currentTarget.style.color = "#fcf9f7";
                }}
                onMouseLeave={(e) => {
                  e.currentTarget.style.backgroundColor = "rgba(255, 255, 255, 0.2)";
                  e.currentTarget.style.color = "#1C1B1A";
                }}
              >
                Get pilot access
              </button>
            </div>
          </div>
        </section>

        {/* ── Section: The Problem ────────────────────────────────────── */}
        <section className="reveal-section" style={{ padding: "120px 0" }}>
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "1fr 2fr",
              gap: 48,
              alignItems: "baseline",
            }}
          >
            <div className="stagger-item">
              <h2
                className="font-headline"
                style={{
                  fontSize: 28,
                  letterSpacing: "0.02em",
                  color: "#1C1B1A",
                  fontWeight: 400,
                }}
              >
                The Problem
              </h2>
            </div>

            <div className="stagger-item">
              <p
                className="font-body"
                style={{
                  fontSize: 17,
                  lineHeight: 1.85,
                  color: "#4a4640",
                  fontWeight: 300,
                }}
              >
                Autonomous agents operate in a probabilistic state space. Without boundaries, a simple
                task can spiral into a costly cycle of API calls and recursive logic. Traditional
                monitoring is reactive; by the time an alert fires, resources have already been consumed.
              </p>
            </div>
          </div>
        </section>

        <div className="hairline-separator" />

        {/* ── Section: The Guard ──────────────────────────────────────── */}
        <section className="reveal-section" style={{ padding: "120px 0" }}>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 2fr", gap: 48 }}>
            <div className="stagger-item">
              <h2
                className="font-headline"
                style={{
                  fontSize: 28,
                  letterSpacing: "0.02em",
                  color: "#1C1B1A",
                  fontWeight: 400,
                }}
              >
                The Guard
              </h2>
            </div>

            <div className="stagger-item">
              <p
                className="font-body"
                style={{
                  fontSize: 17,
                  lineHeight: 1.85,
                  color: "#4a4640",
                  fontWeight: 300,
                  marginBottom: 36,
                }}
              >
                AgentOS provides an architectural envelope around your models. It enforces execution limits
                and cost boundaries at runtime.
              </p>

              <div
                style={{
                  backgroundColor: "#FAFAFA",
                  padding: "36px 32px",
                  borderLeft: "3px solid #F2C6CE",
                  fontFamily: "'JetBrains Mono', monospace",
                  fontSize: 14,
                  color: "#1C1B1A",
                  whiteSpace: "pre",
                  lineHeight: 1.9,
                  overflowX: "auto",
                  borderRadius: "0 6px 6px 0",
                  boxShadow: "0 2px 10px rgba(28, 27, 26, 0.02)",
                }}
              >
{`> pip install agentos

import agentos
from your_app import Agent

agent = Agent()
# Wrap your agent with strict, calm boundaries.
safe_agent = agentos.protect(agent, max_cost=5.00, max_loops=10)
safe_agent.run(task)`}
              </div>
            </div>
          </div>
        </section>

        <div className="hairline-separator" />

        {/* ── Section: The Alert ──────────────────────────────────────── */}
        <section className="reveal-section" style={{ padding: "120px 0" }}>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 2fr", gap: 48 }}>
            <div className="stagger-item">
              <h2
                className="font-headline"
                style={{
                  fontSize: 28,
                  letterSpacing: "0.02em",
                  color: "#1C1B1A",
                  fontWeight: 400,
                }}
              >
                The Alert
              </h2>
            </div>

            <div className="stagger-item">
              {/* Event 1 */}
              <div
                style={{
                  display: "flex",
                  alignItems: "flex-start",
                  gap: 24,
                  marginBottom: 36,
                  cursor: "pointer",
                }}
              >
                <div
                  style={{
                    width: 1,
                    height: 56,
                    backgroundColor: "rgba(28, 27, 26, 0.12)",
                    marginTop: 4,
                  }}
                />
                <div>
                  <p
                    className="font-body"
                    style={{
                      fontSize: 11,
                      color: "#7b766f",
                      marginBottom: 6,
                      textTransform: "uppercase",
                      letterSpacing: "0.15em",
                      fontWeight: 500,
                    }}
                  >
                    Process 0xA4F
                  </p>
                  <p
                    className="font-body"
                    style={{
                      fontSize: 16,
                      color: "#1C1B1A",
                      fontWeight: 300,
                    }}
                  >
                    Executing reasoning step 4...
                  </p>
                </div>
              </div>

              {/* Event 2 */}
              <div
                style={{
                  display: "flex",
                  alignItems: "flex-start",
                  gap: 24,
                  marginBottom: 36,
                  cursor: "pointer",
                }}
              >
                <div
                  style={{
                    width: 1,
                    height: 56,
                    backgroundColor: "rgba(28, 27, 26, 0.12)",
                    marginTop: 4,
                  }}
                />
                <div>
                  <p
                    className="font-body"
                    style={{
                      fontSize: 11,
                      color: "#7b766f",
                      marginBottom: 6,
                      textTransform: "uppercase",
                      letterSpacing: "0.15em",
                      fontWeight: 500,
                    }}
                  >
                    Process 0xA4F
                  </p>
                  <p
                    className="font-body"
                    style={{
                      fontSize: 16,
                      color: "#1C1B1A",
                      fontWeight: 300,
                    }}
                  >
                    API call to external tool...
                  </p>
                </div>
              </div>

              {/* Event 3 (Boundary Hit) */}
              <div
                style={{
                  display: "flex",
                  alignItems: "flex-start",
                  gap: 24,
                  cursor: "pointer",
                }}
              >
                <div
                  style={{
                    width: 2,
                    height: 56,
                    backgroundColor: "#F2C6CE",
                    marginTop: 4,
                  }}
                />
                <div>
                  <p
                    className="font-body"
                    style={{
                      fontSize: 11,
                      color: "#c46684",
                      marginBottom: 6,
                      textTransform: "uppercase",
                      letterSpacing: "0.15em",
                      display: "flex",
                      alignItems: "center",
                      gap: 8,
                      fontWeight: 600,
                    }}
                  >
                    <span
                      style={{
                        width: 6,
                        height: 6,
                        borderRadius: "50%",
                        backgroundColor: "#F2C6CE",
                        display: "inline-block",
                      }}
                    />
                    Boundary Reached
                  </p>
                  <p
                    className="font-body"
                    style={{
                      fontSize: 16,
                      color: "#1C1B1A",
                      fontWeight: 400,
                    }}
                  >
                    Process halted. Cost limit ($5.00) exceeded.
                  </p>
                </div>
              </div>
            </div>
          </div>
        </section>

        <div className="hairline-separator" />

        {/* ── Action Section ──────────────────────────────────────────── */}
        <section
          className="reveal-section"
          style={{
            padding: "140px 0",
            textAlign: "center",
            position: "relative",
          }}
        >
          <h2
            className="font-display stagger-item"
            style={{
              fontSize: "clamp(32px, 5vw, 44px)",
              color: "#1C1B1A",
              marginBottom: 40,
              fontWeight: 400,
              letterSpacing: "0.04em",
            }}
          >
            Restraint is power.
          </h2>

          <div
            className="stagger-item"
            style={{ display: "flex", justifyContent: "center", gap: 16 }}
          >
            <button
              onClick={() => setShowPilotModal(true)}
              className="font-body btn-hover"
              style={{
                border: "1px solid #1C1B1A",
                color: "#1C1B1A",
                backgroundColor: "transparent",
                padding: "14px 36px",
                fontSize: 14,
                letterSpacing: "0.08em",
                fontWeight: 500,
                cursor: "pointer",
                borderRadius: 2,
              }}
              onMouseEnter={(e) => {
                e.currentTarget.style.backgroundColor = "#1C1B1A";
                e.currentTarget.style.color = "#fcf9f7";
              }}
              onMouseLeave={(e) => {
                e.currentTarget.style.backgroundColor = "transparent";
                e.currentTarget.style.color = "#1C1B1A";
              }}
            >
              Get pilot access
            </button>
          </div>
        </section>
      </main>

      {/* ── Footer ──────────────────────────────────────────────────── */}
      <footer
        style={{
          width: "100%",
          padding: "80px 0 60px",
          borderTop: "1px solid rgba(28, 27, 26, 0.08)",
          backgroundColor: "transparent",
        }}
      >
        <div
          style={{
            display: "flex",
            flexDirection: "row",
            justifyContent: "space-between",
            alignItems: "center",
            maxWidth: 1400,
            margin: "0 auto",
            padding: "0 64px",
            flexWrap: "wrap",
            gap: 24,
          }}
        >
          <div
            className="font-display"
            style={{
              fontSize: 14,
              letterSpacing: "0.2em",
              textTransform: "uppercase",
              color: "#1C1B1A",
            }}
          >
            AgentOS
          </div>

          <div style={{ display: "flex", gap: 32, alignItems: "center" }}>
            <Link
              href="/dashboard"
              className="font-body"
              style={{
                fontSize: 12,
                letterSpacing: "0.06em",
                color: "#7b766f",
                textDecoration: "none",
                transition: "color .3s",
              }}
              onMouseEnter={(e) => ((e.currentTarget as HTMLElement).style.color = "#1C1B1A")}
              onMouseLeave={(e) => ((e.currentTarget as HTMLElement).style.color = "#7b766f")}
            >
              Documentation
            </Link>
            <a
              href="#guard"
              className="font-body"
              style={{
                fontSize: 12,
                letterSpacing: "0.06em",
                color: "#7b766f",
                textDecoration: "none",
                transition: "color .3s",
              }}
              onMouseEnter={(e) => ((e.currentTarget as HTMLElement).style.color = "#1C1B1A")}
              onMouseLeave={(e) => ((e.currentTarget as HTMLElement).style.color = "#7b766f")}
            >
              Safety protocol
            </a>
            <a
              href="#"
              className="font-body"
              style={{
                fontSize: 12,
                letterSpacing: "0.06em",
                color: "#7b766f",
                textDecoration: "none",
                transition: "color .3s",
              }}
              onMouseEnter={(e) => ((e.currentTarget as HTMLElement).style.color = "#1C1B1A")}
              onMouseLeave={(e) => ((e.currentTarget as HTMLElement).style.color = "#7b766f")}
            >
              Legal
            </a>
          </div>

          <div
            className="font-body"
            style={{
              fontSize: 12,
              letterSpacing: "0.04em",
              color: "#7b766f",
            }}
          >
            © AgentOS. Stability through restraint.
          </div>
        </div>
      </footer>

      {/* ── Pilot Access Modal ────────────────────────────────────────── */}
      {showPilotModal && (
        <div
          style={{
            position: "fixed",
            inset: 0,
            backgroundColor: "rgba(28, 27, 26, 0.45)",
            backdropFilter: "blur(4px)",
            WebkitBackdropFilter: "blur(4px)",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            zIndex: 100,
            padding: 24,
          }}
          onClick={() => setShowPilotModal(false)}
        >
          <div
            style={{
              backgroundColor: "#fcf9f7",
              padding: "44px 40px",
              maxWidth: 480,
              width: "100%",
              borderRadius: 6,
              border: "1px solid rgba(28, 27, 26, 0.12)",
              boxShadow: "0 20px 60px rgba(28, 27, 26, 0.15)",
              position: "relative",
            }}
            onClick={(e) => e.stopPropagation()}
          >
            <h3
              className="font-display"
              style={{
                fontSize: 24,
                marginBottom: 12,
                color: "#1C1B1A",
                fontWeight: 400,
              }}
            >
              Request Pilot Access
            </h3>
            <p
              className="font-body"
              style={{
                fontSize: 14,
                color: "#7b766f",
                lineHeight: 1.6,
                marginBottom: 28,
                fontWeight: 300,
              }}
            >
              AgentOS is currently onboarding selective teams running autonomous agents in production.
            </p>

            {submitted ? (
              <div
                style={{
                  padding: "24px 20px",
                  backgroundColor: "rgba(242, 198, 206, 0.3)",
                  border: "1px solid #F2C6CE",
                  borderRadius: 6,
                  color: "#1C1B1A",
                  fontSize: 14,
                  lineHeight: 1.6,
                }}
              >
                <div style={{ fontWeight: 600, marginBottom: 4, fontFamily: "'Noto Serif', serif", fontSize: 16 }}>
                  Pilot Access Confirmed
                </div>
                <div style={{ color: "#4a4640", fontSize: 13, marginBottom: 16 }}>
                  We recorded your application for <strong>{email}</strong>. Our engineering team will reach out with early access keys.
                </div>
                <button
                  type="button"
                  onClick={() => {
                    setShowPilotModal(false);
                    setSubmitted(false);
                    setEmail("");
                    setName("");
                    setCompany("");
                    setUseCase("");
                  }}
                  style={{
                    padding: "8px 18px",
                    backgroundColor: "#1C1B1A",
                    color: "#fcf9f7",
                    border: "none",
                    borderRadius: 3,
                    cursor: "pointer",
                    fontSize: 12,
                    fontWeight: 500,
                  }}
                >
                  Close
                </button>
              </div>
            ) : (
              <form onSubmit={handlePilotSubmit}>
                {submitError && (
                  <div
                    style={{
                      padding: "10px 14px",
                      backgroundColor: "rgba(184, 32, 48, 0.08)",
                      border: "1px solid rgba(184, 32, 48, 0.2)",
                      borderRadius: 4,
                      color: "var(--red)",
                      fontSize: 12,
                      marginBottom: 16,
                    }}
                  >
                    ✕ {submitError}
                  </div>
                )}

                <div style={{ marginBottom: 14 }}>
                  <label style={{ display: "block", fontSize: 11, fontWeight: 600, textTransform: "uppercase", letterSpacing: "0.06em", color: "#7b766f", marginBottom: 6 }}>
                    Work Email *
                  </label>
                  <input
                    type="email"
                    required
                    placeholder="you@company.com"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    style={{
                      width: "100%",
                      padding: "11px 14px",
                      borderRadius: 4,
                      border: "1px solid rgba(28, 27, 26, 0.18)",
                      backgroundColor: "#ffffff",
                      fontSize: 14,
                      color: "#1C1B1A",
                      outline: "none",
                      fontFamily: "'Inter', sans-serif",
                    }}
                  />
                </div>

                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12, marginBottom: 14 }}>
                  <div>
                    <label style={{ display: "block", fontSize: 11, fontWeight: 600, textTransform: "uppercase", letterSpacing: "0.06em", color: "#7b766f", marginBottom: 6 }}>
                      Your Name
                    </label>
                    <input
                      type="text"
                      placeholder="Jane Doe"
                      value={name}
                      onChange={(e) => setName(e.target.value)}
                      style={{
                        width: "100%",
                        padding: "11px 14px",
                        borderRadius: 4,
                        border: "1px solid rgba(28, 27, 26, 0.18)",
                        backgroundColor: "#ffffff",
                        fontSize: 14,
                        color: "#1C1B1A",
                        outline: "none",
                        fontFamily: "'Inter', sans-serif",
                      }}
                    />
                  </div>

                  <div>
                    <label style={{ display: "block", fontSize: 11, fontWeight: 600, textTransform: "uppercase", letterSpacing: "0.06em", color: "#7b766f", marginBottom: 6 }}>
                      Company / Team
                    </label>
                    <input
                      type="text"
                      placeholder="Acme Corp"
                      value={company}
                      onChange={(e) => setCompany(e.target.value)}
                      style={{
                        width: "100%",
                        padding: "11px 14px",
                        borderRadius: 4,
                        border: "1px solid rgba(28, 27, 26, 0.18)",
                        backgroundColor: "#ffffff",
                        fontSize: 14,
                        color: "#1C1B1A",
                        outline: "none",
                        fontFamily: "'Inter', sans-serif",
                      }}
                    />
                  </div>
                </div>

                <div style={{ marginBottom: 24 }}>
                  <label style={{ display: "block", fontSize: 11, fontWeight: 600, textTransform: "uppercase", letterSpacing: "0.06em", color: "#7b766f", marginBottom: 6 }}>
                    Agent Framework / Use Case
                  </label>
                  <input
                    type="text"
                    placeholder="e.g. LangChain research assistant, custom agent loop"
                    value={useCase}
                    onChange={(e) => setUseCase(e.target.value)}
                    style={{
                      width: "100%",
                      padding: "11px 14px",
                      borderRadius: 4,
                      border: "1px solid rgba(28, 27, 26, 0.18)",
                      backgroundColor: "#ffffff",
                      fontSize: 14,
                      color: "#1C1B1A",
                      outline: "none",
                      fontFamily: "'Inter', sans-serif",
                    }}
                  />
                </div>

                <div style={{ display: "flex", gap: 12, justifyContent: "flex-end", alignItems: "center" }}>
                  <button
                    type="button"
                    onClick={() => setShowPilotModal(false)}
                    style={{
                      padding: "10px 18px",
                      background: "transparent",
                      border: "none",
                      color: "#7b766f",
                      cursor: "pointer",
                      fontSize: 13,
                    }}
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={submitting}
                    style={{
                      padding: "11px 26px",
                      backgroundColor: submitting ? "#7b766f" : "#1C1B1A",
                      color: "#fcf9f7",
                      border: "none",
                      borderRadius: 3,
                      cursor: submitting ? "not-allowed" : "pointer",
                      fontSize: 13,
                      fontWeight: 500,
                      letterSpacing: "0.04em",
                      transition: "background 0.15s ease",
                    }}
                  >
                    {submitting ? "Securing Slot…" : "Submit Application"}
                  </button>
                </div>
              </form>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
