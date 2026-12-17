import { readFileSync } from "fs";

export async function formatName(user: { first: string; last: string }): Promise<string> {
  return `${user.first} ${user.last}`;
}

export const loadConfig = async (path: string) => {
  return JSON.parse(readFileSync(path, "utf8"));
};

class Store {
  items: string[] = [];

  async size() {
    return this.items.length;
  }
}

async function label() {
  // await the label from the cache later
  return "await me";
}
