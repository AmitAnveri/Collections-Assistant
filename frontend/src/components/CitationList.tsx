import type { Citation } from "../types";
import { fileUrl } from "../api";

interface Props {
  citations: Citation[];
}

function isPdf(name: string): boolean {
  return name.toLowerCase().endsWith(".pdf");
}

export default function CitationList({ citations }: Props) {
  if (!citations.length) return null;
  return (
    <div className="space-y-2">
      <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
        Sources
      </h3>
      <ul className="space-y-2">
        {citations.map((c, i) => (
          <li
            key={`${c.source_file}-${i}`}
            className="rounded-2xl border border-slate-200 bg-white/90 p-3 text-xs"
          >
            <div className="flex items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-mono text-slate-700">{c.source_file}</span>
                {c.invoice_id && (
                  <span className="rounded bg-slate-100 px-2 py-0.5 font-mono text-slate-600">
                    {c.invoice_id}
                  </span>
                )}
              </div>
              {isPdf(c.source_file) && (
                <a
                  href={fileUrl(c.source_file)}
                  download={c.source_file}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex shrink-0 items-center gap-1 rounded-full border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50"
                  title="Download PDF"
                >
                  <svg className="h-3 w-3" viewBox="0 0 24 24" fill="none">
                    <path
                      d="M12 4v12m0 0l-4-4m4 4l4-4M4 20h16"
                      stroke="currentColor"
                      strokeWidth="2"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                    />
                  </svg>
                  PDF
                </a>
              )}
            </div>
            <p className="mt-2 text-slate-600">{c.snippet}</p>
          </li>
        ))}
      </ul>
    </div>
  );
}
