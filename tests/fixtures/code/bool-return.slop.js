function isAdult(age) {
  if (age >= 18) {
    return true;
  } else {
    return false;
  }
}

const isEmpty = (list) => {
  if (list.length === 0) return false; else return true;
};

function hasRole(user, role) {
  if (user.roles.includes(role) && (user.active || user.admin)) { return true } else { return false }
}
