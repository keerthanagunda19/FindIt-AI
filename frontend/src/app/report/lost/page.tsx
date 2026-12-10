"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import MapPinPicker from "@/components/MapPinPicker";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function ReportLostPage() {
  const { user } = useAuth();
  const router = useRouter();

  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [category, setCategory] = useState("wallet");
  const [timestamp, setTimestamp] = useState(new Date().toISOString().slice(0, 16));
  const [locationText, setLocationText] = useState("Main Library");
  const [lat, setLat] = useState(37.7752);
  const [lng, setLng] = useState(-122.4189);
  const [radiusMeters, setRadiusMeters] = useState(500);
  const [marks, setMarks] = useState("");
  const [contactPref, setContactPref] = useState("in_app");
  const [files, setFiles] = useState<FileList | null>(null);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  if (!user) {
    return (
      <div className="mx-auto max-w-lg rounded-xl border border-slate-200 bg-white p-8 text-center">
        <p className="mb-4 text-sm text-slate-600">
          Please sign in to report a lost item so our Detective AI can notify you on matches.
        </p>
        <Link
          href="/login"
          className="inline-block rounded-lg bg-indigo-600 px-5 py-2 text-sm font-semibold text-white"
        >
          Sign In
        </Link>
      </div>
    );
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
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
      fd.append("radius_meters", String(radiusMeters));
      fd.append("location_text", locationText);
      if (marks) fd.append("distinguishing_marks", marks);
      fd.append("contact_preference", contactPref);
      if (files) {
        Array.from(files).forEach((f) => fd.append("photos", f));
      }

      await apiFetch("/items/lost?sync_agent=true", {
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
      <h1 className="text-2xl font-bold text-slate-900">Report a Lost Item</h1>
      <p className="mt-1 text-sm text-slate-600">
        Our Detective AI will extract attributes and immediately scan found items.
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
              placeholder="e.g. Brown Bellroy Leather Wallet"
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
          <label className="mb-1 block text-sm font-medium text-slate-700">Description *</label>
          <textarea
            required
            rows={3}
            placeholder="Describe brand, color, material, and anything distinctive..."
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
          />
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-sm font-medium text-slate-700">
              Distinguishing Marks
            </label>
            <input
              type="text"
              placeholder="e.g. Coffee stain, small scratch, sticker"
              value={marks}
              onChange={(e) => setMarks(e.target.value)}
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="mb-1 block text-sm font-medium text-slate-700">
              When Lost *
            </label>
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
            Location Name &amp; Map Pin *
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
            radiusMeters={radiusMeters}
            showRadius
            onRadiusChange={setRadiusMeters}
            onChange={(newLat, newLng, label) => {
              setLat(newLat);
              setLng(newLng);
              if (label) setLocationText(label);
            }}
          />
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-sm font-medium text-slate-700">
              Photos (Optional)
            </label>
            <input
              type="file"
              accept="image/*"
              multiple
              onChange={(e) => setFiles(e.target.files)}
              className="w-full text-xs text-slate-600"
            />
          </div>
          <div>
            <label className="mb-1 block text-sm font-medium text-slate-700">
              Contact Preference
            </label>
            <select
              value={contactPref}
              onChange={(e) => setContactPref(e.target.value)}
              className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm"
            >
              <option value="in_app">In-App Anonymized Chat</option>
              <option value="email">Email + In-App</option>
            </select>
          </div>
        </div>

        <button
          type="submit"
          disabled={submitting}
          className="w-full rounded-xl bg-indigo-600 py-3 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
        >
          {submitting ? "Running Detective AI..." : "Submit Lost Report"}
        </button>
      </form>
    </div>
  );
}
