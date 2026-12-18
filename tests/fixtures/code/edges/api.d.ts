// Load the module's types
declare module "billing" {
  export function charge(amount: number, currency: string, idempotencyKey?: string): Promise<void>;
  export function refund(id: string, reason: string): Promise<void>;
  export class Client {
    constructor(token: string);
    async(name: string): void;
    get(path: string, query?: Record<string, string>): Promise<unknown>;
  }
}

declare function format(value: number, locale: string): string;
export declare const VERSION: string;
