// The items of a that are also in b, in a's order: a linear search per item, the slow path.
function common(a, b) {
  return a.filter((x) => b.includes(x));
}

module.exports = { common };
