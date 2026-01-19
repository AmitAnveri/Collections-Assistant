import AnswerPanel from "./AnswerPanel";
import CitationList from "./CitationList";
import type { Turn } from "../types";

interface Props {
  turn: Turn;
}

export default function ChatMessage({ turn }: Props) {
  if (turn.role === "user") {
    return (
      <div className="flex justify-end">
        <div className="max-w-[80%] rounded-2xl rounded-tr-sm bg-slate-900 px-4 py-2.5 text-sm text-white shadow-sm whitespace-pre-wrap">
          {turn.question}
        </div>
      </div>
    );
  }

  if (turn.status === "loading") {
    return (
      <div className="flex justify-start">
        <div className="rounded-2xl rounded-tl-sm border border-slate-200 bg-white/85 px-4 py-3 text-sm text-slate-500 shadow-sm">
          <span className="inline-flex items-center gap-2">
            <span className="h-2 w-2 animate-pulse rounded-full bg-slate-400" />
            Thinking...
          </span>
        </div>
      </div>
    );
  }

  if (turn.status === "error") {
    return (
      <div className="flex justify-start">
        <div className="max-w-[85%] rounded-2xl rounded-tl-sm border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800 shadow-sm">
          {turn.error ?? "Something went wrong."}
        </div>
      </div>
    );
  }

  return (
    <div className="flex justify-start">
      <div className="max-w-[85%] space-y-3">
        <AnswerPanel response={turn.response!} />
        {turn.response!.citations.length > 0 && (
          <CitationList citations={turn.response!.citations} />
        )}
      </div>
    </div>
  );
}
