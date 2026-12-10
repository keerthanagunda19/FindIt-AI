"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Search, MapPin, Clock, ShieldCheck, Sparkles, ArrowRight } from "lucide-react";
import { API_URL, apiFetch } from "@/lib/api";

interface ItemImage {
  id: string;
  public_url: string;
  privacy_redacted: boolean;
}

interface Item {
  id: string;
  type: "lost" | "found";
  status: string;
  title: string;
  description: string;
  category: string;
  location_text: string;
  timestamp: string;
  attributes_json: Record<string, unknown>;
  images: ItemImage[];
}

const CATEGORIES = [
  "all",
  "wallet",
  "phone",
  "keys",
  "bag",
  "laptop",
  "id_card",
  "electronics",
  "accessories",
  "other",
];

export default function HomePage() {
  const [items, setItems] = useState<Item[]>([]);
  const [loading, setLoading] = useState(true);
  const [typeFilter, setTypeFilter] = useState<"all" | "lost" | "found">("all");
  const [category, setCategory] = useState("all");
  const [query, setQuery] = useState("");

  useEffect(() => {
    const params = new URLSearchParams();
    if (typeFilter !== "all") params.set("type", typeFilter);
    if (category !== "all") params.set("category", category);
    if (query.trim()) params.set("q", query.trim());

    setLoading(true);
    apiFetch<Item[]>(`/items?${params.toString()}`)
      .then(setItems)
      .catch(() => setItems([]))
      .finally(() => setLoading(false));
  }, [typeFilter, category, query]);

  return (
    <div className="space-y-8">
      {/* Hero */}
      <section className="rounded-2xl bg-gradient-to-br from-indigo-950 via-slate-900 to-slate-900 p-6 text-white shadow-lg sm:p-10">
        <div className="max-w-3xl space-y-4">
          <div className="inline-flex items-center gap-2 rounded-full bg-indigo-500/20 px-3 py-1 text-xs font-medium text-indigo-200 ring-1 ring-indigo-400/30">
            <Sparkles className="h-3.5 w-3.5" />
            Autonomous AI Detective • Multimodal Matching • Zero-Leak Verification
          </div>
          <h1 className="text-3xl font-bold tracking-tight sm:text-4xl">
            The Lost &amp; Found Detective
          </h1>
          <p className="text-sm text-slate-300 sm:text-base">
            Stop scrolling endless photo lists. Report a lost or found item and let our autonomous
            AI agent extract attributes, match across photos, descriptions, time &amp; GPS, verify
            the true owner with hidden-detail questions, and coordinate a safe handover.
          </p>
          <div className="flex flex-wrap gap-3 pt-2">
            <Link
              href="/report/lost"
              className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white shadow hover:bg-indigo-500"
            >
              I Lost Something
              <ArrowRight className="h-4 w-4" />
            </Link>
            <Link
              href="/report/found"
              className="inline-flex items-center gap-2 rounded-xl bg-emerald-600 px-5 py-2.5 text-sm font-semibold text-white shadow hover:bg-emerald-500"
            >
              I Found Something
              <ArrowRight className="h-4 w-4" />
            </Link>
          </div>
        </div>
      </section>

      {/* Filters */}
      <section className="flex flex-col gap-3 rounded-xl border border-slate-200 bg-white p-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="relative flex-1">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search by item, brand, color, or location..."
            className="w-full rounded-lg border border-slate-200 py-2 pl-9 pr-3 text-sm focus:border-indigo-500 focus:outline-none"
          />
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {(["all", "lost", "found"] as const).map((t) => (
            <button
              key={t}
              onClick={() => setTypeFilter(t)}
              className={`rounded-lg px-3 py-1.5 text-xs font-semibold capitalize ${
                typeFilter === t
                  ? "bg-indigo-600 text-white"
                  : "bg-slate-100 text-slate-700 hover:bg-slate-200"
              }`}
            >
              {t}
            </button>
          ))}
          <select
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700"
          >
            {CATEGORIES.map((c) => (
              <option key={c} value={c}>
                {c === "all" ? "All Categories" : c.replace("_", " ")}
              </option>
            ))}
          </select>
        </div>
      </section>

      {/* Feed */}
      {loading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {[1, 2, 3].map((i) => (
            <div key={i} className="h-64 animate-pulse rounded-xl bg-slate-200" />
          ))}
        </div>
      ) : items.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-10 text-center text-sm text-slate-500">
          No items match your filters yet. Be the first to report one!
        </div>
      ) : (
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {items.map((item) => (
            <div
              key={item.id}
              className="flex flex-col overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm transition hover:shadow-md"
            >
              <div className="relative h-44 bg-slate-100">
                {item.images?.[0] ? (
                  <img
                    src={`${API_URL}${item.images[0].public_url}`}
                    alt={item.title}
                    className="h-full w-full object-cover"
                  />
                ) : (
                  <div className="flex h-full items-center justify-center text-xs text-slate-400">
                    No photo provided
                  </div>
                )}
                <span
                  className={`absolute left-3 top-3 rounded-full px-2.5 py-0.5 text-xs font-semibold uppercase text-white ${
                    item.type === "lost" ? "bg-rose-600" : "bg-emerald-600"
                  }`}
                >
                  {item.type}
                </span>
                <span className="absolute right-3 top-3 rounded-full bg-slate-900/80 px-2.5 py-0.5 text-xs font-medium text-white">
                  {item.status}
                </span>
              </div>
              <div className="flex flex-1 flex-col justify-between p-4">
                <div className="space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-medium uppercase tracking-wider text-indigo-600">
                      {item.category.replace("_", " ")}
                    </span>
                    {item.images?.[0]?.privacy_redacted && (
                      <span className="inline-flex items-center gap-1 text-[11px] text-amber-700">
                        <ShieldCheck className="h-3 w-3" /> Privacy Blurred
                      </span>
                    )}
                  </div>
                  <h3 className="font-semibold text-slate-900">{item.title}</h3>
                  <p className="line-clamp-2 text-sm text-slate-600">
                    {item.description}
                  </p>
                </div>

                <div className="mt-4 space-y-1 border-t border-slate-100 pt-3 text-xs text-slate-500">
                  <div className="flex items-center gap-1.5">
                    <MapPin className="h-3.5 w-3.5 text-slate-400" />
                    {item.location_text}
                  </div>
                  <div className="flex items-center gap-1.5">
                    <Clock className="h-3.5 w-3.5 text-slate-400" />
                    {new Date(item.timestamp).toLocaleString()}
                  </div>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
