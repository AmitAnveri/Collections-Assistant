import type { EmailResponse, QueryResponse } from "./types";

const BASE = "http://localhost:8000";

export async function postQuery(question: string): Promise<QueryResponse> {
  const r = await fetch(`${BASE}/query`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
  });
  if (!r.ok) throw new Error(`Query failed: ${r.status} ${await r.text()}`);
  return r.json();
}

export async function postDraftEmail(invoice_id: string): Promise<EmailResponse> {
  const r = await fetch(`${BASE}/draft-email`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ invoice_id }),
  });
  if (!r.ok) throw new Error(`Draft email failed: ${r.status} ${await r.text()}`);
  return r.json();
}

export async function getHealth(): Promise<{ status: string; chroma_docs: number }> {
  const r = await fetch(`${BASE}/health`);
  return r.json();
}

export function fileUrl(filename: string): string {
  return `${BASE}/files/${encodeURIComponent(filename)}`;
}
