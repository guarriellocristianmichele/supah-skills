function isAdult(age) {
  return age >= 18;
}

function sign(x) {
  if (x > 0) {
    return true;
  } else if (x < 0) {
    return false;
  }
  return null;
}

function cached(key) {
  if (cache.has(key)) {
    hits += 1;
    return true;
  } else {
    return false;
  }
}

function either(a, b) {
  if (a) return false; else return false || b;
}

// if (a) { return true; } else { return false; }
const sample = "if (a) { return true; } else { return false; }";
