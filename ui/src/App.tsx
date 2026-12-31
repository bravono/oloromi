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

export default function App() {
  const [status, setStatus] = useState<Status>("idle");
  const [level, setLevel] = useState(0);
  const [transcript, setTranscript] = useState("Hold Right Ctrl & speak Hausa...");
  const [matched, setMatched] = useState<string | null>(null);
  const [matchType, setMatchType] = useState<"fuzzy" | "ai">("fuzzy");
  const [score, setScore] = useState<number>(0);
  const [message, setMessage] = useState<string>("");
  const [messageEn, setMessageEn] = useState<string>("");
  const [instructionsHa, setInstructionsHa] = useState<string>("");
  const [instructionsEn, setInstructionsEn] = useState<string>("");
  const [helpCommands, setHelpCommands] = useState<HelpCommand[]>([]);
  const [lang, setLang] = useState<Lang>("ha");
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
    idle: "#64748b",
    listening: "#16a34a",
    processing: "#eab308",
    executed: "#008751",
    confirm: "#f59e0b",
    retry: "#ef4444",
    error: "#dc2626",
    help: "#3b82f6",
  };

  return (
    <div style={{
      minHeight: "100vh",
      display: "flex",
      alignItems: "center",
      justifyContent: "center",
      background: "#0f172a",
      fontFamily: "system-ui, -apple-system, sans-serif",
      color: "#f8fafc",
      padding: 16,
    }}>
      <div style={{
        background: "#1e293b",
        border: "1px solid #334155",
        borderRadius: 16,
        padding: 20,
        boxShadow: "0 20px 50px rgba(0,0,0,0.45)",
      }}>
        {/* Header */}
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 14 }}>
          <div>
            <div style={{ fontWeight: 700, fontSize: 18 }}>Oloromi</div>
            <div style={{ fontSize: 12, color: "#94a3b8" }}>Hausa Pack • Oní ọ̀rọ̀ mi</div>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <button
              type="button"
              onClick={() => (authUser ? handleLogout() : setShowAuth((v) => !v))}
              title={authUser ? `Signed in as ${authUser} (click to sign out)` : "Sign in or Sign up"}
              style={{
                padding: "4px 8px",
                borderRadius: 999,
                border: "1px solid #475569",
                background: authUser ? "#065f46" : "#0f172a",
                color: "#e2e8f0",
                fontSize: 11,
                fontWeight: 600,
                cursor: "pointer",
              }}
            >
              {authUser ? "Sign Out" : "Sign In"}
            </button>
            <button
              type="button"
              onClick={() => sendAction("help")}
              title="Show available commands"
              style={{
                padding: "4px 8px",
                borderRadius: 999,
                border: "1px solid #475569",
                background: status === "help" ? "#1d4ed8" : "#0f172a",
                color: "#e2e8f0",
                fontSize: 11,
                fontWeight: 600,
                cursor: "pointer",
              }}
            >
              Help ?
            </button>
            <button
              type="button"
              onClick={() => setLang((prev) => (prev === "ha" ? "en" : "ha"))}
              title="Switch language"
              style={{
                padding: "4px 8px",
                borderRadius: 999,
                border: "1px solid #475569",
                background: "#0f172a",
                color: "#e2e8f0",
                fontSize: 11,
                fontWeight: 600,
                cursor: "pointer",
              }}
            >
              {lang === "ha" ? "HA -> EN" : "EN -> HA"}
            </button>
            <span style={{
              padding: "4px 10px",
              borderRadius: 999,
              fontSize: 11,
              fontWeight: 600,
              textTransform: "uppercase",
              background: badgeColor[status],
              color: "#fff",
            }}>
              {status}
            </span>
          </div>
        </div>

        {/* Auth Panel */}
        {showAuth && !authUser && (
          <form
            onSubmit={handleAuthSubmit}
            style={{
              background: "#0f172a",
              border: "1px solid #334155",
              borderRadius: 10,
              padding: 12,
              marginBottom: 14,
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
                    padding: "3px 8px",
                    borderRadius: 6,
                    border: "none",
                    background: authMode === "login" ? "#2563eb" : "#1e293b",
                    color: "#f8fafc",
                    fontSize: 11,
                    fontWeight: 600,
                    cursor: "pointer",
                  }}
                >
                  Sign In
                </button>
                <button
                  type="button"
                  onClick={() => setAuthMode("signup")}
                  style={{
                    padding: "3px 8px",
                    borderRadius: 6,
                    border: "none",
                    background: authMode === "signup" ? "#2563eb" : "#1e293b",
                    color: "#f8fafc",
                    fontSize: 11,
                    fontWeight: 600,
                    cursor: "pointer",
                  }}
                >
                  Sign Up
                </button>
              </div>
              <select
                value={authEnv}
                onChange={(e) => setAuthEnv(e.target.value as "prod" | "dev")}
                style={{
                  background: "#1e293b",
                  color: "#e2e8f0",
                  border: "1px solid #475569",
                  borderRadius: 6,
                  padding: "2px 6px",
                  fontSize: 11,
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
                  padding: "6px 8px",
                  borderRadius: 6,
                  border: "1px solid #334155",
                  background: "#1e293b",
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
                padding: "6px 8px",
                borderRadius: 6,
                border: "1px solid #334155",
                background: "#1e293b",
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
                padding: "6px 8px",
                borderRadius: 6,
                border: "1px solid #334155",
                background: "#1e293b",
                color: "#f8fafc",
                fontSize: 12,
              }}
            />
            {authError && <div style={{ color: "#fca5a5", fontSize: 11 }}>{authError}</div>}
            <button
              type="submit"
              disabled={authBusy}
              style={{
                padding: "7px 10px",
                borderRadius: 6,
                border: "none",
                background: "#008751",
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
          height: 8,
          background: "#0f172a",
          borderRadius: 999,
          overflow: "hidden",
          marginBottom: 16,
        }}>
          <div style={{
            height: "100%",
            width: `${status === "listening" ? Math.max(8, level * 100) : 0}%`,
            background: "#22c55e",
            transition: "width 60ms linear",
          }} />
        </div>

        {/* Transcript */}
        <div style={{
          background: "#0f172a",
          borderRadius: 10,
          padding: 12,
          marginBottom: 12,
          minHeight: 48,
        }}>
          <div style={{ fontSize: 11, color: "#64748b", marginBottom: 4 }}>HEARD</div>
          <div style={{ fontSize: 15, fontWeight: 500 }}>{transcript}</div>
        </div>

        {/* Confidence & Match */}
        {matched && (
          <div style={{ marginBottom: 12 }}>
            <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12, marginBottom: 4 }}>
              <span style={{ color: "#cbd5e1" }}>
                {matchType === "ai" ? "AI Match: " : "Match: "}
                <strong>{matched}</strong>
              </span>
              <span style={{ color: score >= 78 ? "#4ade80" : "#fbbf24" }}>{Math.round(score)}%</span>
            </div>
            <div style={{ height: 6, background: "#0f172a", borderRadius: 999, overflow: "hidden" }}>
              <div style={{
                height: "100%",
                width: `${score}%`,
                background: score >= 78 ? "#22c55e" : "#f59e0b",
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
            marginBottom: status === "confirm" || (status === "error" && (instructionsHa || instructionsEn)) ? 12 : 0,
          }}>
            {lang === "en" && messageEn ? messageEn : message}
          </div>
        )}

        {/* App Not Found Instructions */}
        {status === "error" && (instructionsHa || instructionsEn) && (
          <div style={{
            background: "#450a0a",
            border: "1px solid #991b1b",
            borderRadius: 10,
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
            background: "#0f172a",
            border: "1px solid #334155",
            borderRadius: 10,
            padding: 10,
            marginTop: 10,
            maxHeight: 220,
            overflowY: "auto",
            display: "flex",
            flexDirection: "column",
            gap: 8,
          }}>
            {helpCommands.map((c) => (
              <div key={c.id} style={{ fontSize: 12, borderBottom: "1px solid #1e293b", paddingBottom: 6 }}>
                <div style={{ fontWeight: 600, color: "#93c5fd" }}>{c.label}</div>
                <div style={{ color: "#94a3b8", marginTop: 2 }}>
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
                padding: "8px 12px",
                borderRadius: 8,
                border: "none",
                background: "#008751",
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
                padding: "8px 12px",
                borderRadius: 8,
                border: "1px solid #475569",
                background: "transparent",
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