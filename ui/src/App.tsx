import { useEffect, useRef, useState } from "react";

type Status = "idle" | "listening" | "processing" | "executed" | "confirm" | "retry" | "error" | "help";
type Lang = "ha" | "en";

interface HelpCommand {
  id: string;
  label: string;
  phrases: string[];
}

interface WsEvent {
  type: string;
  state?: Status;
  value?: number;
  transcript?: string;
  matched?: string;
  score?: number;
  match_type?: "fuzzy" | "ai";
  message?: string;
  message_en?: string;
  instructions_ha?: string;
  instructions_en?: string;
  commands?: HelpCommand[];
  language?: string;
}

const glassPanel: React.CSSProperties = {
  background: "linear-gradient(135deg, rgba(255,255,255,0.12) 0%, rgba(255,255,255,0.04) 100%)",
  backdropFilter: "blur(24px) saturate(160%)",
  WebkitBackdropFilter: "blur(24px) saturate(160%)",
  border: "1px solid rgba(255,255,255,0.18)",
  boxShadow: "0 24px 60px rgba(0,0,0,0.45), inset 0 1px 0 rgba(255,255,255,0.22)",
};

const glassPill: React.CSSProperties = {
  background: "rgba(255,255,255,0.08)",
  backdropFilter: "blur(12px)",
  WebkitBackdropFilter: "blur(12px)",
  border: "1px solid rgba(255,255,255,0.16)",
  color: "#f1f5f9",
  borderRadius: 999,
  fontSize: 11,
  fontWeight: 600,
  cursor: "pointer",
  transition: "all 160ms ease",
};

export default function App() {
  const [status, setStatus] = useState<Status>("idle");
  const [level, setLevel] = useState(0);
  const [transcript, setTranscript] = useState("Hold Right Ctrl & speak...");
  const [matched, setMatched] = useState<string | null>(null);
  const [matchType, setMatchType] = useState<"fuzzy" | "ai">("fuzzy");
  const [score, setScore] = useState<number>(0);
  const [message, setMessage] = useState<string>("");
  const [messageEn, setMessageEn] = useState<string>("");
  const [instructionsHa, setInstructionsHa] = useState<string>("");
  const [instructionsEn, setInstructionsEn] = useState<string>("");
  const [helpCommands, setHelpCommands] = useState<HelpCommand[]>([]);
  const [lang, setLang] = useState<Lang>("ha");
  const [speechLang, setSpeechLang] = useState<string>("ha");
  const [showAuth, setShowAuth] = useState(false);
  const [authMode, setAuthMode] = useState<"login" | "signup">("login");
  const [authEnv, setAuthEnv] = useState<"prod" | "dev">("prod");
  const [authName, setAuthName] = useState("");
  const [authEmail, setAuthEmail] = useState("");
  const [authPassword, setAuthPassword] = useState("");
  const [authUser, setAuthUser] = useState<string | null>(null);
  const [authError, setAuthError] = useState<string | null>(null);
  const [authBusy, setAuthBusy] = useState(false);
  const wsRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    fetch("http://127.0.0.1:8765/api/auth/status")
      .then((r) => r.json())
      .then((d) => {
        if (d.authenticated && d.email) setAuthUser(d.email);
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    const ws = new WebSocket("ws://127.0.0.1:8765/ws");
    wsRef.current = ws;

    ws.onmessage = (event) => {
      const data: WsEvent = JSON.parse(event.data);
      if (data.type === "level" && typeof data.value === "number") {
        setLevel(data.value);
      } else if (data.type === "language" && data.language) {
        setSpeechLang(data.language);
      } else if (data.type === "state" && data.state) {
        setStatus(data.state);
        if (data.state === "idle") setLevel(0);
      } else if (data.type === "result" && data.state) {
        setStatus(data.state);
        setLevel(0);
        if (data.transcript) setTranscript(data.transcript);
        setMatched(data.matched ?? null);
        setMatchType(data.match_type ?? "fuzzy");
        setScore(data.score ?? 0);
        setMessage(data.message ?? "");
        setMessageEn(data.message_en ?? "");
        setInstructionsHa(data.instructions_ha ?? "");
        setInstructionsEn(data.instructions_en ?? "");
        setHelpCommands(data.commands ?? []);
      }
    };

    return () => ws.close();
  }, []);

  const handleSpeechLangChange = (newLang: string) => {
    setSpeechLang(newLang);
    wsRef.current?.send(JSON.stringify({ action: "set_language", language: newLang }));
  };

  const sendAction = (action: "confirm" | "cancel" | "help") => {
    wsRef.current?.send(JSON.stringify({ action }));
  };

  const handleAuthSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setAuthError(null);
    setAuthBusy(true);
    try {
      const endpoint = authMode === "login" ? "/api/auth/login" : "/api/auth/signup";
      const payload =
        authMode === "login"
          ? { email: authEmail, password: authPassword, env: authEnv }
          : { name: authName, email: authEmail, password: authPassword, env: authEnv };
      const res = await fetch(`http://127.0.0.1:8765${endpoint}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (data.ok) {
        setAuthUser(data.email || authEmail);
        setShowAuth(false);
        setAuthPassword("");
      } else {
        setAuthError(data.error || "Authentication failed");
      }
    } catch {
      setAuthError("Could not reach local server");
    } finally {
      setAuthBusy(false);
    }
  };

  const handleLogout = async () => {
    await fetch("http://127.0.0.1:8765/api/auth/logout", { method: "POST" }).catch(() => {});
    setAuthUser(null);
  };

  const badgeColor: Record<Status, string> = {
    idle: "rgba(148,163,184,0.28)",
    listening: "rgba(34,197,94,0.38)",
    processing: "rgba(234,179,8,0.38)",
    executed: "rgba(16,185,129,0.42)",
    confirm: "rgba(245,158,11,0.42)",
    retry: "rgba(239,68,68,0.42)",
    error: "rgba(220,38,38,0.45)",
    help: "rgba(59,130,246,0.42)",
  };

  const langCode = speechLang.toUpperCase();
  const langToggleLabel = lang === "ha" ? `${langCode} -> EN` : `EN -> ${langCode}`;

  return (
    <div style={{
      minHeight: "100vh",
      display: "flex",
      alignItems: "center",
      justifyContent: "center",
      background: "radial-gradient(circle at 18% 20%, #1e3a8a 0%, #0f172a 45%, #020617 100%)",
      fontFamily: "'Inter', system-ui, -apple-system, sans-serif",
      color: "#f8fafc",
      padding: 20,
    }}>
      <div style={{
        ...glassPanel,
        width: 420,
        borderRadius: 24,
        padding: 22,
        display: "flex",
        flexDirection: "column",
        gap: 14,
      }}>
        {/* Top Bar: Brand + Status */}
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <div>
            <div style={{ fontWeight: 700, fontSize: 19, letterSpacing: "-0.02em" }}>Oloromi</div>
            <div style={{ fontSize: 12, color: "rgba(226,232,240,0.68)" }}>Oní ọ̀rọ̀ mi • Voice Control</div>
          </div>
          <span style={{
            padding: "5px 12px",
            borderRadius: 999,
            fontSize: 11,
            fontWeight: 700,
            letterSpacing: "0.04em",
            textTransform: "uppercase",
            background: badgeColor[status],
            border: "1px solid rgba(255,255,255,0.2)",
            color: "#fff",
          }}>
            {status}
          </span>
        </div>

        {/* Control Strip */}
        <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
          <select
            value={speechLang}
            onChange={(e) => handleSpeechLangChange(e.target.value)}
            title="Speech recognition language"
            style={{
              ...glassPill,
              padding: "5px 10px",
              background: "rgba(15,23,42,0.55)",
            }}
          >
            <option value="ha">Hausa</option>
            <option value="yo">Yoruba</option>
            <option value="ig">Igbo</option>
            <option value="auto">Auto</option>
          </select>

          <button
            type="button"
            onClick={() => setLang((prev) => (prev === "ha" ? "en" : "ha"))}
            title="Switch display language"
            style={{ ...glassPill, padding: "5px 10px" }}
          >
            {langToggleLabel}
          </button>

          <button
            type="button"
            onClick={() => sendAction("help")}
            title="Show available commands"
            style={{
              ...glassPill,
              padding: "5px 10px",
              background: status === "help" ? "rgba(59,130,246,0.45)" : "rgba(255,255,255,0.08)",
            }}
          >
            ? Help
          </button>

          <button
            type="button"
            onClick={() => (authUser ? handleLogout() : setShowAuth((v) => !v))}
            title={authUser ? `Signed in as ${authUser} (click to sign out)` : "Sign in or Sign up"}
            style={{
              ...glassPill,
              marginLeft: "auto",
              padding: "5px 12px",
              background: authUser ? "rgba(16,185,129,0.35)" : "rgba(255,255,255,0.08)",
            }}
          >
            {authUser ? "Sign Out" : "Sign In"}
          </button>
        </div>

        {/* Auth Panel */}
        {showAuth && !authUser && (
          <form
            onSubmit={handleAuthSubmit}
            style={{
              background: "rgba(15,23,42,0.55)",
              border: "1px solid rgba(255,255,255,0.14)",
              borderRadius: 16,
              padding: 14,
              display: "flex",
              flexDirection: "column",
              gap: 8,
            }}
          >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <div style={{ display: "flex", gap: 6 }}>
                <button
                  type="button"
                  onClick={() => setAuthMode("login")}
                  style={{
                    ...glassPill,
                    padding: "4px 10px",
                    background: authMode === "login" ? "rgba(59,130,246,0.5)" : "transparent",
                  }}
                >
                  Sign In
                </button>
                <button
                  type="button"
                  onClick={() => setAuthMode("signup")}
                  style={{
                    ...glassPill,
                    padding: "4px 10px",
                    background: authMode === "signup" ? "rgba(59,130,246,0.5)" : "transparent",
                  }}
                >
                  Sign Up
                </button>
              </div>
              <select
                value={authEnv}
                onChange={(e) => setAuthEnv(e.target.value as "prod" | "dev")}
                style={{
                  ...glassPill,
                  padding: "3px 8px",
                  background: "rgba(15,23,42,0.7)",
                }}
              >
                <option value="prod">Prod</option>
                <option value="dev">Dev</option>
              </select>
            </div>
            {authMode === "signup" && (
              <input
                type="text"
                placeholder="Full name"
                value={authName}
                onChange={(e) => setAuthName(e.target.value)}
                required
                style={{
                  padding: "8px 10px",
                  borderRadius: 10,
                  border: "1px solid rgba(255,255,255,0.14)",
                  background: "rgba(255,255,255,0.06)",
                  color: "#f8fafc",
                  fontSize: 12,
                }}
              />
            )}
            <input
              type="email"
              placeholder="Email"
              value={authEmail}
              onChange={(e) => setAuthEmail(e.target.value)}
              required
              style={{
                padding: "8px 10px",
                borderRadius: 10,
                border: "1px solid rgba(255,255,255,0.14)",
                background: "rgba(255,255,255,0.06)",
                color: "#f8fafc",
                fontSize: 12,
              }}
            />
            <input
              type="password"
              placeholder="Password"
              value={authPassword}
              onChange={(e) => setAuthPassword(e.target.value)}
              required
              style={{
                padding: "8px 10px",
                borderRadius: 10,
                border: "1px solid rgba(255,255,255,0.14)",
                background: "rgba(255,255,255,0.06)",
                color: "#f8fafc",
                fontSize: 12,
              }}
            />
            {authError && <div style={{ color: "#fca5a5", fontSize: 11 }}>{authError}</div>}
            <button
              type="submit"
              disabled={authBusy}
              style={{
                padding: "8px 12px",
                borderRadius: 10,
                border: "none",
                background: "linear-gradient(135deg, #10b981 0%, #059669 100%)",
                color: "#fff",
                fontSize: 12,
                fontWeight: 600,
                cursor: "pointer",
              }}
            >
              {authBusy ? "Please wait..." : authMode === "login" ? "Sign In" : "Create Account"}
            </button>
          </form>
        )}

        {/* Live Audio Bar */}
        <div style={{
          height: 6,
          background: "rgba(255,255,255,0.08)",
          borderRadius: 999,
          overflow: "hidden",
        }}>
          <div style={{
            height: "100%",
            width: `${status === "listening" ? Math.max(8, level * 100) : 0}%`,
            background: "linear-gradient(90deg, #4ade80, #22d3ee)",
            transition: "width 60ms linear",
          }} />
        </div>

        {/* Transcript Card */}
        <div style={{
          background: "rgba(15,23,42,0.45)",
          border: "1px solid rgba(255,255,255,0.1)",
          borderRadius: 16,
          padding: 14,
          minHeight: 54,
        }}>
          <div style={{ fontSize: 10, letterSpacing: "0.08em", color: "rgba(148,163,184,0.8)", marginBottom: 4 }}>
            HEARD
          </div>
          <div style={{ fontSize: 15, fontWeight: 500, lineHeight: 1.4 }}>{transcript}</div>
        </div>

        {/* Confidence & Match */}
        {matched && (
          <div>
            <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12, marginBottom: 5 }}>
              <span style={{ color: "#e2e8f0" }}>
                {matchType === "ai" ? "AI Match: " : "Match: "}
                <strong>{matched}</strong>
              </span>
              <span style={{ color: score >= 78 ? "#4ade80" : "#fbbf24", fontWeight: 600 }}>
                {Math.round(score)}%
              </span>
            </div>
            <div style={{ height: 6, background: "rgba(255,255,255,0.08)", borderRadius: 999, overflow: "hidden" }}>
              <div style={{
                height: "100%",
                width: `${score}%`,
                background: score >= 78 ? "linear-gradient(90deg, #22c55e, #4ade80)" : "#f59e0b",
                transition: "width 200ms ease",
              }} />
            </div>
          </div>
        )}

        {/* Reply Message */}
        {(message || messageEn) && (
          <div style={{
            fontSize: 13,
            color: status === "error" ? "#fca5a5" : "#e2e8f0",
            lineHeight: 1.45,
          }}>
            {lang === "en" && messageEn ? messageEn : message}
          </div>
        )}

        {/* App Not Found Instructions */}
        {status === "error" && (instructionsHa || instructionsEn) && (
          <div style={{
            background: "rgba(127,29,29,0.45)",
            border: "1px solid rgba(248,113,113,0.35)",
            borderRadius: 14,
            padding: 12,
            fontSize: 12,
            color: "#fecaca",
            whiteSpace: "pre-line",
            lineHeight: 1.5,
          }}>
            {lang === "en" ? instructionsEn : instructionsHa}
          </div>
        )}

        {/* Help Command List */}
        {status === "help" && helpCommands.length > 0 && (
          <div style={{
            background: "rgba(15,23,42,0.5)",
            border: "1px solid rgba(255,255,255,0.12)",
            borderRadius: 14,
            padding: 12,
            maxHeight: 220,
            overflowY: "auto",
            display: "flex",
            flexDirection: "column",
            gap: 8,
          }}>
            {helpCommands.map((c) => (
              <div key={c.id} style={{ fontSize: 12, borderBottom: "1px solid rgba(255,255,255,0.08)", paddingBottom: 6 }}>
                <div style={{ fontWeight: 600, color: "#93c5fd" }}>{c.label}</div>
                <div style={{ color: "rgba(203,213,225,0.75)", marginTop: 2 }}>
                  {c.phrases.map((p) => `"${p}"`).join(" • ")}
                </div>
              </div>
            ))}
          </div>
        )}

        {/* Confirmation Buttons */}
        {status === "confirm" && (
          <div style={{ display: "flex", gap: 8 }}>
            <button
              onClick={() => sendAction("confirm")}
              style={{
                flex: 1,
                padding: "9px 14px",
                borderRadius: 12,
                border: "none",
                background: "linear-gradient(135deg, #10b981 0%, #059669 100%)",
                color: "#fff",
                fontWeight: 600,
                cursor: "pointer",
              }}
            >
              Eh (Yes)
            </button>
            <button
              onClick={() => sendAction("cancel")}
              style={{
                flex: 1,
                padding: "9px 14px",
                borderRadius: 12,
                border: "1px solid rgba(255,255,255,0.18)",
                background: "rgba(255,255,255,0.06)",
                color: "#e2e8f0",
                fontWeight: 600,
                cursor: "pointer",
              }}
            >
              A'a (Cancel)
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
