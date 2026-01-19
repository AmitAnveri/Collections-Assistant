import { useEffect, useRef, useState } from "react";
import ChatMessage from "./components/ChatMessage";
import DraftEmailDialog from "./components/DraftEmailDialog";
import QueryBox from "./components/QueryBox";
import { getHealth, postQuery } from "./api";
import type { Turn } from "./types";

let nextId = 1;
const id = () => `t${nextId++}`;

export default function App() {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [loading, setLoading] = useState(false);
  const [health, setHealth] = useState<string>("unknown");
  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    getHealth()
      .then((h) => setHealth(`${h.status} · ${h.chroma_docs} chunks`))
      .catch(() => setHealth("unreachable"));
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [turns.length]);

  async function ask(question: string) {
    const userTurn: Turn = { id: id(), role: "user", question };
    const placeholderId = id();
    const loadingTurn: Turn = { id: placeholderId, role: "assistant", status: "loading" };
    setTurns((t) => [...t, userTurn, loadingTurn]);
    setLoading(true);
    try {
      const r = await postQuery(question);
      setTurns((t) =>
        t.map((tt) =>
          tt.id === placeholderId
            ? { id: placeholderId, role: "assistant", status: "ok", response: r }
            : tt,
        ),
      );
    } catch (e: any) {
      const message = e?.message ?? String(e);
      setTurns((t) =>
        t.map((tt) =>
          tt.id === placeholderId
            ? { id: placeholderId, role: "assistant", status: "error", error: message }
            : tt,
        ),
      );
    } finally {
      setLoading(false);
    }
  }

  const isEmpty = turns.length === 0;

  return (
    <div className="cloud-bg min-h-screen flex flex-col">
      <header className="px-6 pt-6 shrink-0">
        <div className="mx-auto max-w-3xl">
          <h1 className="text-base font-medium tracking-wide text-slate-900">
            Collections Assistant
          </h1>
          <p className="text-[11px] text-slate-500">backend: {health}</p>
        </div>
      </header>

      {isEmpty ? (
        <main className="flex-1 flex items-center justify-center px-6 py-10">
          <div className="w-full max-w-3xl">
            <div className="text-center mb-10">
              <h2 className="font-serif text-5xl md:text-6xl font-medium text-slate-900 leading-tight">
                What do you need help with today?
              </h2>
              <p className="mt-4 text-sm text-slate-600">
                Ask about invoices, contracts, payments, or disputes.
              </p>
            </div>
            <QueryBox onSubmit={ask} loading={loading} />
            <div className="mt-6 flex justify-center">
              <DraftEmailDialog />
            </div>
          </div>
        </main>
      ) : (
        <>
          <main className="flex-1 overflow-y-auto px-6 py-6">
            <div className="mx-auto max-w-3xl space-y-4">
              {turns.map((t) => (
                <ChatMessage key={t.id} turn={t} />
              ))}
              <div ref={bottomRef} />
            </div>
          </main>
          <div className="sticky bottom-0 px-6 pt-3 pb-4 bg-gradient-to-t from-white via-white/85 to-transparent">
            <div className="mx-auto max-w-3xl space-y-3">
              <div className="flex justify-center">
                <DraftEmailDialog />
              </div>
              <QueryBox onSubmit={ask} loading={loading} compact />
            </div>
          </div>
        </>
      )}

      {isEmpty && (
        <footer className="px-6 pb-6 shrink-0">
          <p className="mx-auto max-w-3xl text-center text-xs text-slate-500">
            Collections Assistant can make mistakes. Verify against source documents.
          </p>
        </footer>
      )}
    </div>
  );
}
