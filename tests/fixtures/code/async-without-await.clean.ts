export async function getUser(id: string): Promise<{ id: string; name: string }> {
  const res = await fetch(`/users/${id}`);
  return res.json();
}

export const sumPages = async (pages: AsyncIterable<number>) => {
  let total = 0;
  for await (const n of pages) {
    total += n;
  }
  return total;
};

async function* chunks(items: string[]) {
  yield* items;
}

class Base {
  async run(): Promise<void> {
    await this.start();
  }
  async start(): Promise<void> {}
}

class Worker extends Base {
  async start() {
    this.ready = true;
  }
}

export async function greet(name: string) {
  return `Hello ${await lookup(name)}`;
}
