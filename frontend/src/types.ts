export interface Citation {
  source_file: string;
  invoice_id: string | null;
  snippet: string;
}

export interface QueryResponse {
  answer: string;
  citations: Citation[];
  confidence: number;
  fallback_triggered: boolean;
  fallback_reason: string | null;
}

export interface EmailResponse {
  subject: string;
  body: string;
  grounded_facts: string[];
  fallback_triggered: boolean;
  fallback_reason: string | null;
}

export type AnswerState = "success" | "no_data" | "fallback";

export const NO_DATA_MESSAGE =
  "I don't have that information in the available documents.";

export function classifyState(r: QueryResponse): AnswerState {
  if (r.fallback_triggered) return "fallback";
  if (r.answer.trim() === NO_DATA_MESSAGE) return "no_data";
  return "success";
}

export interface UserTurn {
  id: string;
  role: "user";
  question: string;
}

export interface AssistantTurn {
  id: string;
  role: "assistant";
  status: "loading" | "ok" | "error";
  response?: QueryResponse;
  error?: string;
}

export type Turn = UserTurn | AssistantTurn;
