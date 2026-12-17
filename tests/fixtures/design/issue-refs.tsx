/** The overview of the month (#169, spec #164). Totals moved here in #169. */
// #169 keeps the ledger order; #214 adds the export
export function Overview({ paid, due }: { paid: number; due: number }) {
  /* #169: the chart reads the same ledger */
  return (
    <section>
      {/* see #169 and #214 */}
      <p>Shipped in #169 and #214.</p>
      <a href="https://example.com/#abc">Changelog</a>
      <p style={{ color: "#2f6b4f" }}>Paid {paid}</p>
      <p style={{ color: "#2f6b4f" }}>Due {due}</p>
      <p style={{ borderColor: "#2f6b4f" }}>Settled</p>
      <p style={{ background: "#2f6b4f" }}>Open</p>
      <p style={{ outlineColor: "#2f6b4f" }}>Late</p>
    </section>
  );
}
