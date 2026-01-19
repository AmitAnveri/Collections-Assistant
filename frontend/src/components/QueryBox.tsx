import { useState } from "react";

interface Props {
  onSubmit: (q: string) => void;
  loading: boolean;
  compact?: boolean;
}

export default function QueryBox({ onSubmit, loading, compact = false }: Props) {
  const [q, setQ] = useState("");
  const canSubmit = !loading && q.trim().length > 0;

  function doSubmit() {
    if (!canSubmit) return;
    onSubmit(q.trim());
    setQ("");
  }

  return (
    <form
      className="relative"
      onSubmit={(e) => {
        e.preventDefault();
        doSubmit();
      }}
    >
      <label htmlFor="query-textarea" className="sr-only">
        Ask about invoices, contracts, payments, or disputes
      </label>
      <div
        className={`rounded-3xl bg-white/85 backdrop-blur-md shadow-[0_10px_40px_-12px_rgba(232,90,31,0.25)] border border-white px-5 ${
          compact ? "py-3" : "py-4"
        }`}
      >
        <div className="flex items-end gap-3">
          <textarea
            id="query-textarea"
            className="flex-1 resize-none bg-transparent text-base text-slate-800 placeholder-slate-400 focus:outline-none"
            rows={compact ? 1 : 3}
            placeholder="Ask Me Anything..."
            value={q}
            onChange={(e) => setQ(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                doSubmit();
              }
            }}
          />
          <button
            type="submit"
            aria-label="Submit question"
            disabled={!canSubmit}
            style={{
              backgroundColor: canSubmit ? "#ff6b2c" : "#cbd5e1",
            }}
            className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full text-white shadow-md transition hover:brightness-110 disabled:cursor-not-allowed"
          >
            {loading ? (
              <svg className="h-5 w-5 animate-spin" viewBox="0 0 24 24" fill="none">
                <circle cx="12" cy="12" r="9" stroke="currentColor" strokeWidth="2" opacity="0.3" />
                <path
                  d="M21 12a9 9 0 0 0-9-9"
                  stroke="currentColor"
                  strokeWidth="2"
                  strokeLinecap="round"
                />
              </svg>
            ) : (
              <svg className="h-5 w-5" viewBox="0 0 24 24" fill="none">
                <path
                  d="M12 19V5M5 12l7-7 7 7"
                  stroke="currentColor"
                  strokeWidth="2.4"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
            )}
          </button>
        </div>
        <p className="mt-2 hidden text-[11px] text-slate-400 sm:block">
          Enter to send · Shift+Enter for newline
        </p>
      </div>
    </form>
  );
}
