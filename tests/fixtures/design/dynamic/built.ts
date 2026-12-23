import { logger } from "./logger";

type Item = { name: string; size: string; stock: number };

/** `${name} · ${size}` in one string */
export function subtitle(item: Item): string {
  return `${item.name} · ${item.size}`;
}

export const label = (item: Item) => item.name + " · " + item.size;

export function facts(item: Item) {
  // item.name + " · " + item.size
  if (!item.name) {
    logger.warn(`${item.name} · ${item.size}`);
    console.log([item.name, item.size].join(" · "));
    throw new Error("No name · " + item.size);
  }
  return [item.name, item.size]
    .filter((fact) => fact !== "")
    .join(" · ");
}
