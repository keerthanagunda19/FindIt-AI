"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import MapPinPicker from "@/components/MapPinPicker";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function ReportFoundPage() {
  const { user } = useAuth();
  const router = useRouter();

  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [category, setCategory] = useState("wallet");
  const [timestamp, setTimestamp] = useState(new Date().toISOString().slice(0, 16));
  const [locationText, setLocationText] = useState("Main Library");
  const [lat, setLat] = useState(37.7752);
  const [lng, setLng] = useState(-122.4189);
  const [custody, setCustody] = useState("security_desk");
  const [marks, setMarks] = useState("");
  const [hiddenNotes, setHiddenNotes] = useState("");
  const [redactSensitive, setRedactSensitive] = useState(false);
  const [files, setFiles] = useState<FileList | null>(null);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  if (!user) {
    return (
      <div className="mx-auto max-w-lg rounded-xl border border-slate-200 bg-white p-8 text-center">
        <p className="mb-4 text-sm text-slate-600">
          Please sign in to report a found item.
        </p>
        <Link
          href="/login"
          className="inline-block rounded-lg bg-emerald-600 px-5 py-2 text-sm font-semibold text-white"
        >
          Sign In
        </Link>
      </div>
    );
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!files || files.length === 0) {
      setError("A photo is required when reporting a found item.");
      return;
    }
    setError("");
    setSubmitting(true);
    try {
      const fd = new FormData();
      fd.append("title", title);
      fd.append("description", description);
      fd.append("category", category);
      fd.append("timestamp", new Date(timestamp).toISOString());
      fd.append("lat", String(lat));
      fd.append("lng", String(lng));
      fd.append("location_text", locationText);
      fd.append("custody_location", custody);
      if (marks) fd.append("distinguishing_marks", marks);
      if (hiddenNotes) fd.append("hidden_notes", hiddenNotes);
      fd.append("redact_sensitive", String(redactSensitive));
      Array.from(files).forEach((f) => fd.append("photos", f));

      await apiFetch("/items/found?sync_agent=true", {
        method: "POST",
        body: fd,
      });
      router.push("/dashboard");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to submit report");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-2xl rounded-2xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8">
      <h1 className="text-2xl font-bold text-slate-900">Report a Found Item</h1>
      <p className="mt-1 text-sm text-slate-600">
        Hidden details you enter are kept strictly private and used by our AI agent to verify the real owner.
      </p>

      {error && (
        <div className="mt-4 rounded-lg bg-rose-50 p-3 text-sm text-rose-700">{error}</div>
      )}

      <form onSubmit={handleSubmit} className="mt-6 space-y-5">
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-sm font-medium text-slate-700">Item Title *</label>
            <input
              type="text"
              required
              placeholder="e.g. Found Brown Leather Wallet"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="mb-1 block text-sm font-medium text-slate-700">Category</label>
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm"
            >
              <option value="wallet">Wallet</option>
              <option value="phone">Phone</option>
              <option value="keys">Keys</option>
              <option value="bag">Bag / Backpack</option>
              <option value="laptop">Laptop / Tablet</option>
              <option value="id_card">ID Card / Passport</option>
              <option value="electronics">Electronics</option>
              <option value="accessories">Accessories</option>
              <option value="other">Other</option>
            </select>
          </div>
        </div>

        <div>
          <label className="mb-1 block text-sm font-medium text-slate-700">Public Description *</label>
          <textarea
            required
            rows={2}
            placeholder="Describe general appearance without giving away secret details..."
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
          />
        </div>

        <div className="rounded-xl border border-amber-200 bg-amber-50/70 p-4">
          <label className="mb-1 block text-sm font-semibold text-amber-900">
            Hidden Verification Details (Never Shown Publicly)
          </label>
          <textarea
            rows={2}
            placeholder="e.g. Inside: Chase Visa + Campus Gym card; Wallpaper: Golden Retriever; Serial ends in 9K2P"
            value={hiddenNotes}
            onChange={(e) => setHiddenNotes(e.target.value)}
            className="w-full rounded-lg border border-amber-200 bg-white px-3 py-2 text-sm"
          />
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-sm font-medium text-slate-700">
              Where Item is Kept *
            </label>
            <select
              value={custody}
              onChange={(e) => setCustody(e.target.value)}
              className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm"
            >
              <option value="security_desk">Security Desk</option>
              <option value="drop_off_point">Official Drop-Off Point</option>
              <option value="finder_holds">Finder Holds It</option>
            </select>
          </div>
          <div>
            <label className="mb-1 block text-sm font-medium text-slate-700">When Found *</label>
            <input
              type="datetime-local"
              required
              value={timestamp}
              onChange={(e) => setTimestamp(e.target.value)}
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
            />
          </div>
        </div>

        <div>
          <label className="mb-1 block text-sm font-medium text-slate-700">
            Location Found &amp; Map Pin *
          </label>
          <input
            type="text"
            required
            value={locationText}
            onChange={(e) => setLocationText(e.target.value)}
            className="mb-2 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
          />
          <MapPinPicker
            lat={lat}
            lng={lng}
            onChange={(newLat, newLng, label) => {
              setLat(newLat);
              setLng(newLng);
              if (label) setLocationText(label);
            }}
          />
        </div>

        <div className="space-y-2">
          <label className="block text-sm font-medium text-slate-700">
            Photo (Required) *
          </label>
          <input
            type="file"
            required
            accept="image/*"
            multiple
            onChange={(e) => setFiles(e.target.files)}
            className="w-full text-xs text-slate-600"
          />
          <label className="flex items-center gap-2 text-xs text-slate-600">
            <input
              type="checkbox"
              checked={redactSensitive}
              onChange={(e) => setRedactSensitive(e.target.checked)}
              className="accent-emerald-600"
            />
            Blur sensitive regions (IDs, cards, faces) in public view
          </label>
        </div>

        <button
          type="submit"
          disabled={submitting}
          className="w-full rounded-xl bg-emerald-600 py-3 text-sm font-semibold text-white hover:bg-emerald-700 disabled:opacity-60"
        >
          {submitting ? "Running Detective AI..." : "Submit Found Report"}
        </button>
      </form>
    </div>
  );
}
