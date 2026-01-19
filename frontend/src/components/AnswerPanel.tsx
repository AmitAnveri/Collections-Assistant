import { classifyState, type QueryResponse } from "../types";

interface Props {
  response: QueryResponse;
}

const BADGES = {
  success: { label: "Answer", className: "bg-emerald-100 text-emerald-800 border-emerald-300" },
  no_data: { label: "No data", className: "bg-slate-100 text-slate-700 border-slate-300" },
  fallback: { label: "Guardrail triggered", className: "bg-amber-100 text-amber-900 border-amber-300" },
} as const;

export default function AnswerPanel({ response }: Props) {
  const state = classifyState(response);
  const badge = BADGES[state];
  return (
    <div className="rounded-md border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex items-center justify-between mb-3">
        <span className={`inline-block rounded-full border px-3 py-1 text-xs font-semibold ${badge.className}`}>
          {badge.label}
        </span>
        {state !== "fallback" && (
          <span className="text-xs text-slate-500">
            confidence {(response.confidence * 100).toFixed(0)}%
          </span>
        )}
      </div>
      <p className="whitespace-pre-wrap text-sm leading-6 text-slate-800">{response.answer}</p>
      {state === "fallback" && response.fallback_reason && (
        <p className="mt-3 text-xs text-amber-800">Reason: {response.fallback_reason}</p>
      )}
    </div>
  );
}
