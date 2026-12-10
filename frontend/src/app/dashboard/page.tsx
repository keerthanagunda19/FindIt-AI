"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  Bell,
  CheckCircle2,
  MessageSquare,
  ShieldAlert,
  Sparkles,
  CalendarClock,
} from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";

interface Item {
  id: string;
  user_id: string;
  type: "lost" | "found";
  status: string;
  title: string;
  category: string;
  location_text: string;
  timestamp: string;
}

interface Match {
  id: string;
  lost_id: string;
  found_id: string;
  score: number;
  score_breakdown: Record<string, number>;
  explanation: string;
  status: string;
  lost_item?: Item;
  found_item?: Item;
}

interface NotificationItem {
  id: string;
  title: string;
  message: string;
  is_read: boolean;
  created_at: string;
}

interface VerificationQuestion {
  id: string;
  question: string;
  hint?: string;
}

interface ChatMessage {
  id: string;
  sender_label: string;
  content: string;
  was_redacted: boolean;
  created_at: string;
}

export default function DashboardPage() {
  const { user, loading: authLoading } = useAuth();
  const [myItems, setMyItems] = useState<Item[]>([]);
  const [matches, setMatches] = useState<Match[]>([]);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [activeMatch, setActiveMatch] = useState<Match | null>(null);

  // Verification state
  const [questions, setQuestions] = useState<VerificationQuestion[]>([]);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [verifyMsg, setVerifyMsg] = useState("");

  // Chat state
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [chatInput, setChatInput] = useState("");

  // Handover state
  const [handoverLoc, setHandoverLoc] = useState("Main Campus Security Desk");
  const [handoverAddr, setHandoverAddr] = useState("Building A, Ground Floor");
  const [handoverTime, setHandoverTime] = useState(
    new Date(Date.now() + 86400000).toISOString().slice(0, 16)
  );
  const [consentContact, setConsentContact] = useState(false);

  const loadAll = async () => {
    try {
      const [its, ms, notifs] = await Promise.all([
        apiFetch<Item[]>("/items?mine=true"),
        apiFetch<Match[]>("/matches"),
        apiFetch<NotificationItem[]>("/notifications"),
      ]);
      setMyItems(its);
      setMatches(ms);
      setNotifications(notifs);
    } catch {
      // ignore if unauthenticated
    }
  };

  useEffect(() => {
    if (user) loadAll();
  }, [user]);

  const openMatchPanel = async (m: Match) => {
    setActiveMatch(m);
    setVerifyMsg("");
    setQuestions([]);
    setAnswers({});
    if (["Verified", "Handover Scheduled", "Returned/Closed"].includes(m.status)) {
      const msgs = await apiFetch<ChatMessage[]>(`/messages/${m.id}`).catch(() => []);
      setMessages(msgs);
    } else {
      setMessages([]);
    }
  };

  const startVerification = async (matchId: string) => {
    try {
      const res = await apiFetch<{
        questions: VerificationQuestion[];
        attempts: number;
        max_attempts: number;
      }>(`/matches/${matchId}/verify/start`, { method: "POST" });
      setQuestions(res.questions);
      setVerifyMsg(`Attempt ${res.attempts + 1} of ${res.max_attempts}`);
    } catch (err) {
      setVerifyMsg(err instanceof Error ? err.message : "Could not start verification");
    }
  };

  const submitAnswers = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeMatch) return;
    try {
      const payload = {
        answers: questions.map((q) => ({
          question_id: q.id,
          answer: answers[q.id] || "",
        })),
      };
      const res = await apiFetch<{
        status: string;
        confidence: number;
        feedback: string;
      }>(`/matches/${activeMatch.id}/verify/answer`, {
        method: "POST",
        body: JSON.stringify(payload),
      });
      setVerifyMsg(`${res.status.toUpperCase()} (${res.confidence}%): ${res.feedback}`);
      await loadAll();
      if (res.status === "passed") {
        setActiveMatch({ ...activeMatch, status: "Verified" });
        const msgs = await apiFetch<ChatMessage[]>(`/messages/${activeMatch.id}`).catch(() => []);
        setMessages(msgs);
      }
    } catch (err) {
      setVerifyMsg(err instanceof Error ? err.message : "Verification error");
    }
  };

  const sendChat = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeMatch || !chatInput.trim()) return;
    const msg = await apiFetch<ChatMessage>("/messages", {
      method: "POST",
      body: JSON.stringify({ match_id: activeMatch.id, content: chatInput }),
    });
    setMessages((prev) => [...prev, msg]);
    setChatInput("");
  };

  const scheduleHandover = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeMatch) return;
    await apiFetch(`/matches/${activeMatch.id}/handover`, {
      method: "POST",
      body: JSON.stringify({
        location_name: handoverLoc,
        location_address: handoverAddr,
        scheduled_time: new Date(handoverTime).toISOString(),
        custody_type: "security_desk",
        consent_share_contact: consentContact,
      }),
    });
    setVerifyMsg("Safe handover scheduled!");
    await loadAll();
  };

  const completeRecovery = async () => {
    if (!activeMatch) return;
    await apiFetch(`/matches/${activeMatch.id}/complete`, { method: "POST" });
    setVerifyMsg("Case marked Returned/Closed!");
    await loadAll();
  };

  if (authLoading) return <div className="p-8 text-sm text-slate-500">Loading...</div>;

  if (!user) {
    return (
      <div className="mx-auto max-w-lg rounded-xl border border-slate-200 bg-white p-8 text-center">
        <p className="mb-4 text-sm text-slate-600">Sign in to view your reports and matches.</p>
        <Link href="/login" className="rounded-lg bg-indigo-600 px-5 py-2 text-sm font-semibold text-white">
          Sign In
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Detective Dashboard</h1>
          <p className="text-sm text-slate-600">Track your reports, AI matches, verifications, and handovers.</p>
        </div>
        <div className="flex gap-2">
          <Link href="/report/lost" className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white">
            + Report Lost
          </Link>
          <Link href="/report/found" className="rounded-lg bg-emerald-600 px-4 py-2 text-xs font-semibold text-white">
            + Report Found
          </Link>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        {/* Left 2 cols: Matches + My Items */}
        <div className="space-y-6 lg:col-span-2">
          <section className="rounded-2xl border border-slate-200 bg-white p-5">
            <h2 className="mb-4 flex items-center gap-2 text-lg font-semibold">
              <Sparkles className="h-5 w-5 text-indigo-600" />
              AI Matches ({matches.length})
            </h2>
            {matches.length === 0 ? (
              <p className="text-sm text-slate-500">No matches yet. The Detective Agent runs automatically on new reports.</p>
            ) : (
              <div className="space-y-3">
                {matches.map((m) => (
                  <div
                    key={m.id}
                    className={`rounded-xl border p-4 transition ${
                      activeMatch?.id === m.id
                        ? "border-indigo-500 bg-indigo-50/40"
                        : "border-slate-200 hover:border-slate-300"
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <span className="text-sm font-semibold text-slate-900">
                          {m.lost_item?.title || "Lost Item"} ↔ {m.found_item?.title || "Found Item"}
                        </span>
                        <p className="mt-0.5 text-xs text-slate-600">{m.explanation}</p>
                      </div>
                      <div className="flex items-center gap-2">
                        <span className="rounded-full bg-indigo-600 px-2.5 py-0.5 text-xs font-bold text-white">
                          {m.score}% Match
                        </span>
                        <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700">
                          {m.status}
                        </span>
                      </div>
                    </div>

                    <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
                      <div className="flex flex-wrap gap-3">
                        <span>Text: {m.score_breakdown?.text_similarity ?? 0}%</span>
                        <span>Visual: {m.score_breakdown?.image_similarity ?? 0}%</span>
                        <span>Attrs: {m.score_breakdown?.attribute_agreement ?? 0}%</span>
                        <span>Distance: {m.score_breakdown?.distance_meters ?? 0}m</span>
                      </div>
                      <button
                        onClick={() => openMatchPanel(m)}
                        className="rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-slate-800"
                      >
                        Manage / Verify
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>

          {/* Active Match Workflow Panel */}
          {activeMatch && (
            <section className="space-y-5 rounded-2xl border border-indigo-200 bg-white p-5 shadow-sm">
              <div className="flex items-center justify-between">
                <h3 className="text-lg font-bold text-slate-900">
                  Recovery Workflow — {activeMatch.status}
                </h3>
                <span className="text-xs text-slate-500">Match ID: {activeMatch.id.slice(0, 8)}</span>
              </div>

              {verifyMsg && (
                <div className="rounded-lg bg-indigo-50 p-3 text-sm font-medium text-indigo-800">
                  {verifyMsg}
                </div>
              )}

              {/* Step 1: Ownership Verification */}
              {["Potential Match", "Verification"].includes(activeMatch.status) && (
                <div className="space-y-3 rounded-xl border border-slate-200 p-4">
                  <div className="flex items-center justify-between">
                    <span className="flex items-center gap-1.5 text-sm font-semibold">
                      <ShieldAlert className="h-4 w-4 text-amber-600" />
                      Ownership Verification
                    </span>
                    {activeMatch.lost_item?.user_id === user.id && questions.length === 0 && (
                      <button
                        onClick={() => startVerification(activeMatch.id)}
                        className="rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white"
                      >
                        Start Verification Questions
                      </button>
                    )}
                  </div>

                  {activeMatch.lost_item?.user_id !== user.id && (
                    <p className="text-xs text-slate-500">
                      Waiting for the claimant (lost item owner) to answer hidden-detail verification questions.
                    </p>
                  )}

                  {questions.length > 0 && (
                    <form onSubmit={submitAnswers} className="space-y-3">
                      {questions.map((q) => (
                        <div key={q.id}>
                          <label className="block text-xs font-semibold text-slate-700">
                            {q.question}
                          </label>
                          {q.hint && <span className="text-[11px] text-slate-400">Hint: {q.hint}</span>}
                          <input
                            type="text"
                            required
                            value={answers[q.id] || ""}
                            onChange={(e) => setAnswers({ ...answers, [q.id]: e.target.value })}
                            className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm"
                          />
                        </div>
                      ))}
                      <button
                        type="submit"
                        className="rounded-lg bg-emerald-600 px-4 py-2 text-xs font-semibold text-white"
                      >
                        Submit Answers
                      </button>
                    </form>
                  )}
                </div>
              )}

              {/* Step 2: Anonymized Chat & Handover */}
              {["Verified", "Handover Scheduled", "Returned/Closed"].includes(activeMatch.status) && (
                <div className="grid gap-4 md:grid-cols-2">
                  <div className="flex flex-col rounded-xl border border-slate-200 p-4">
                    <h4 className="mb-2 flex items-center gap-1.5 text-sm font-semibold">
                      <MessageSquare className="h-4 w-4 text-indigo-600" />
                      Anonymized Chat
                    </h4>
                    <div className="mb-3 h-44 space-y-2 overflow-y-auto rounded-lg bg-slate-50 p-2.5 text-xs">
                      {messages.length === 0 ? (
                        <p className="text-slate-400">No messages yet. Phone/email are auto-redacted until mutual consent.</p>
                      ) : (
                        messages.map((msg) => (
                          <div key={msg.id} className="rounded-lg bg-white p-2 shadow-xs">
                            <span className="font-semibold text-indigo-700">{msg.sender_label}: </span>
                            <span>{msg.content}</span>
                          </div>
                        ))
                      )}
                    </div>
                    <form onSubmit={sendChat} className="flex gap-2">
                      <input
                        type="text"
                        value={chatInput}
                        onChange={(e) => setChatInput(e.target.value)}
                        placeholder="Coordinate pickup safely..."
                        className="flex-1 rounded-lg border border-slate-200 px-3 py-1.5 text-xs"
                      />
                      <button className="rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white">
                        Send
                      </button>
                    </form>
                  </div>

                  <form onSubmit={scheduleHandover} className="space-y-2.5 rounded-xl border border-slate-200 p-4">
                    <h4 className="flex items-center gap-1.5 text-sm font-semibold">
                      <CalendarClock className="h-4 w-4 text-emerald-600" />
                      Safe Handover
                    </h4>
                    <input
                      type="text"
                      value={handoverLoc}
                      onChange={(e) => setHandoverLoc(e.target.value)}
                      placeholder="Pickup location"
                      className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
                    />
                    <input
                      type="text"
                      value={handoverAddr}
                      onChange={(e) => setHandoverAddr(e.target.value)}
                      placeholder="Address / Desk"
                      className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
                    />
                    <input
                      type="datetime-local"
                      value={handoverTime}
                      onChange={(e) => setHandoverTime(e.target.value)}
                      className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
                    />
                    <label className="flex items-center gap-2 text-xs text-slate-600">
                      <input
                        type="checkbox"
                        checked={consentContact}
                        onChange={(e) => setConsentContact(e.target.checked)}
                      />
                      Consent to share contact info
                    </label>
                    <div className="flex gap-2 pt-1">
                      <button
                        type="submit"
                        className="flex-1 rounded-lg bg-emerald-600 py-1.5 text-xs font-semibold text-white"
                      >
                        Schedule
                      </button>
                      {activeMatch.status !== "Returned/Closed" && (
                        <button
                          type="button"
                          onClick={completeRecovery}
                          className="flex items-center gap-1 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-semibold text-white"
                        >
                          <CheckCircle2 className="h-3.5 w-3.5" />
                          Mark Returned
                        </button>
                      )}
                    </div>
                  </form>
                </div>
              )}
            </section>
          )}

          <section className="rounded-2xl border border-slate-200 bg-white p-5">
            <h2 className="mb-3 text-lg font-semibold">My Reports ({myItems.length})</h2>
            <div className="divide-y divide-slate-100">
              {myItems.map((it) => (
                <div key={it.id} className="flex items-center justify-between py-2.5 text-sm">
                  <div>
                    <span
                      className={`mr-2 rounded px-1.5 py-0.5 text-[10px] font-bold uppercase text-white ${
                        it.type === "lost" ? "bg-rose-600" : "bg-emerald-600"
                      }`}
                    >
                      {it.type}
                    </span>
                    <span className="font-medium text-slate-900">{it.title}</span>
                    <span className="ml-2 text-xs text-slate-500">({it.location_text})</span>
                  </div>
                  <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700">
                    {it.status}
                  </span>
                </div>
              ))}
            </div>
          </section>
        </div>

        {/* Right col: Notifications */}
        <aside className="rounded-2xl border border-slate-200 bg-white p-5">
          <h2 className="mb-4 flex items-center gap-2 text-lg font-semibold">
            <Bell className="h-5 w-5 text-indigo-600" />
            Notifications
          </h2>
          <div className="space-y-3">
            {notifications.length === 0 ? (
              <p className="text-xs text-slate-500">No notifications yet.</p>
            ) : (
              notifications.map((n) => (
                <div
                  key={n.id}
                  className={`rounded-xl border p-3 text-xs ${
                    n.is_read ? "border-slate-100 bg-slate-50" : "border-indigo-200 bg-indigo-50/50"
                  }`}
                >
                  <p className="font-semibold text-slate-900">{n.title}</p>
                  <p className="mt-1 text-slate-600">{n.message}</p>
                  <p className="mt-1 text-[10px] text-slate-400">
                    {new Date(n.created_at).toLocaleString()}
                  </p>
                </div>
              ))
            )}
          </div>
        </aside>
      </div>
    </div>
  );
}
