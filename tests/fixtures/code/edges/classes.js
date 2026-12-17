export class Cart {
  #items = [];
  static currency = "EUR";
  onChange = () => this.render();

  get size() {
    return this.#items.length;
  }

  set size(value) {
    throw new Error("size is read-only");
  }

  *[Symbol.iterator]() {
    yield* this.#items;
  }

  async *pages(limit) {
    for (let i = 0; i < limit; i++) yield this.#items.slice(i * 10, i * 10 + 10);
  }

  async load(api) {
    this.#items = await api.items();
  }

  render() {}
}

export const double = async (n) => n * 2;
export const label = async ({ name, title } = {}, suffix = "") => `${title} ${name}${suffix}`;

export function* ids(start, step = 1) {
  for (let id = start; ; id += step) yield id;
}

export function pick({ a, b }, [c] = [], d = a) {
  return a + b + c + d;
}

export const save = async (cart) => {
  localStorage.setItem("cart", JSON.stringify([...cart]));
};
