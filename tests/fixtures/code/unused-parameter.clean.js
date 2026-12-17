function onClick(event, index) {
  return index * 2;
}

function greet(name) {
  return `Hello ${name}`;
}

function log(message, _level) {
  console.log(message);
}

function first() {
  return arguments[0];
}

function pick(a, b = a) {
  return b;
}

function stub(value) {}

app.use(function (err, req, res, next) {
  res.status(500).end();
});

const handler = (event, context) => event.body;

class Shape {
  area(scale) {
    return 0;
  }
}

function style(seed, custom = {}) {
  return { color: seed, ...custom };
}
