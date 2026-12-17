function formatPrice(amount, currency, locale) {
  return amount.toFixed(2) + " " + currency;
}

export async function saveUser(user, options) {
  // options.retry will come later
  await db.insert(user);
}
