export function InvoiceList({ invoices, onSelect }) {
  return (
    <ul>
      {/* Drafts stay hidden until they are sent */}
      {/* ...rest of the rows */}
      {invoices.map((invoice) => (
        <li key={invoice.id} onClick={() => onSelect(invoice)}>
          Don't pay {invoice.number} twice
          // Step 1: this is text on the page, not a comment
        </li>
      ))}
    </ul>
  );
}

function total(invoices, currency) {
  return invoices.reduce((sum, invoice) => sum + invoice.cents, 0);
}

export default total;
