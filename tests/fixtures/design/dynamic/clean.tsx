import { useMemo, useState } from "react";

/** Rows · sorted by size */
export function Clean<T extends { id: string; size: number }>({ rows, limit }: { rows: T[]; limit: number }) {
  const [open, setOpen] = useState<string>("");
  const [labels] = useState<Record<string, string>>({ a: "small · large" });
  const small = useMemo<T[]>(() => rows.filter((r) => r.size > 0 && r.size < limit), [rows, limit]);
  // kept · on purpose → STATUS — 🚀
  return (
    <section title={`${rows.length} · ${limit}`} aria-label={rows.length > 1 ? "a · b" : "c · d"}>
      <title>{rows.length} · Workshop</title>
      {small.length > 3 && small.length < 9 ? <b>Don't wait</b> : null}
      <button title="Size · weight" aria-label="Size · weight" onClick={() => setOpen(open > "a" ? "" : "a")}>
        {labels[open]}
      </button>
      {/* a · b */}
      <ul>{small.map((r) => <li key={r.id} style={{ width: r.size }}>{r.size > 2 ? r.id : null}</li>)}</ul>
      <span>·</span>
      <b>{open}</b>{" · "}<b>{limit}</b>
    </section>
  );
}

/** Second · component */
export function After({ a }: { a: number }) {
  return <p>{a}</p>;
}
