import { useState } from "react";
import { postDraftEmail } from "../api";
import type { EmailResponse } from "../types";

export default function DraftEmailDialog() {
  const [open, setOpen] = useState(false);
  const [invoiceId, setInvoiceId] = useState("");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<EmailResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function submit() {
    if (!invoiceId.trim()) return;
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      const r = await postDraftEmail(invoiceId.trim());
      setResult(r);
    } catch (e: any) {
      setError(e.message ?? String(e));
    } finally {
      setLoading(false);
    }
  }

  return (
    <>
      <button
        onClick={() => setOpen(true)}
        className="inline-flex items-center gap-2 rounded-full bg-white/80 backdrop-blur-md border border-slate-200 px-5 py-2.5 text-sm font-medium text-slate-800 shadow-sm hover:bg-white hover:shadow-md transition"
      >
        <svg className="h-4 w-4 text-brand-500" viewBox="0 0 24 24" fill="none">
          <path
            d="M3 7l9 6 9-6M5 19h14a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v10a2 2 0 0 0 2 2z"
            stroke="currentColor"
            strokeWidth="1.8"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
        Draft Email
      </button>
      {open && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="w-full max-w-2xl rounded-lg bg-white p-6 shadow-xl">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-lg font-semibold">Draft a collections email</h2>
              <button
                className="text-slate-500 hover:text-slate-700"
                onClick={() => {
                  setOpen(false);
                  setResult(null);
                  setError(null);
                }}
              >
                ✕
              </button>
            </div>
            <div className="flex gap-2 mb-4">
              <input
                className="flex-1 rounded-md border border-slate-300 px-3 py-2 text-sm"
                placeholder="Invoice ID (e.g. INV-1003)"
                value={invoiceId}
                onChange={(e) => setInvoiceId(e.target.value)}
              />
              <button
                onClick={submit}
                disabled={loading || !invoiceId.trim()}
                className="rounded-md bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:bg-slate-300"
              >
                {loading ? "Drafting..." : "Generate"}
              </button>
            </div>
            {error && <p className="text-sm text-red-600">{error}</p>}
            {result && result.fallback_triggered && (
              <div className="rounded-md border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900">
                <p className="font-semibold">Guardrail triggered</p>
                <p className="mt-1">{result.fallback_reason}</p>
              </div>
            )}
            {result && !result.fallback_triggered && (
              <div className="space-y-3">
                <div>
                  <p className="text-xs uppercase tracking-wide text-slate-500">Subject</p>
                  <p className="font-medium">{result.subject}</p>
                </div>
                <div>
                  <p className="text-xs uppercase tracking-wide text-slate-500">Body</p>
                  <pre className="whitespace-pre-wrap rounded-md bg-slate-50 p-3 text-sm">{result.body}</pre>
                </div>
                {result.grounded_facts.length > 0 && (
                  <div>
                    <p className="text-xs uppercase tracking-wide text-slate-500">Grounded facts</p>
                    <ul className="list-disc pl-5 text-xs text-slate-700">
                      {result.grounded_facts.map((f, i) => <li key={i}>{f}</li>)}
                    </ul>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </>
  );
}
