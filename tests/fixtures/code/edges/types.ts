type Handler<T> = (event: T, context: { id: string }) => void;

export function on<T>(name: string, handler: Handler<T>): void;
export function on<T>(name: string, handler: Handler<T>, once: boolean): void;
export function on<T>(name: string, handler: Handler<T>, once = false): void {
  listeners.push({ name, handler, once });
}

export function retry(task: () => Promise<void>, times: number, unusedDelay: number): () => Promise<void> {
  return async () => {
    for (let i = 0; i < times; i++) await task();
  };
}

export function map<K, V>(entries: Array<[K, V]>, fn: (value: V, key: K) => V, unusedHint?: string): Map<K, V> {
  return new Map(entries.map(([k, v]) => [k, fn(v, k)]));
}

export abstract class Store<T extends { id: string }> {
  abstract find(id: string): Promise<T | undefined>;
  protected constructor(private readonly name: string) {}

  async has(id: string): Promise<boolean> {
    return (await this.find(id)) !== undefined;
  }
}

const listeners: Array<{ name: string; handler: Handler<unknown>; once: boolean }> = [];
