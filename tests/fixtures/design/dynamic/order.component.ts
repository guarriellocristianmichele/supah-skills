import { Component, input } from "@angular/core";

@Component({
  selector: "app-order",
  template: `
    <p>{{ item().name }} · {{ item().size }}</p>
    <p><b>{{ item().name }}</b> · {{ item().size }}</p>
    <p>{{ item().stock > 0 ? "yes" : "no" }} &middot; in stock</p>
    <p>{{ item().name }}<span>·</span>{{ item().size }}</p>
    <a routerLink="/orders">{{ item().name }} →</a>
    <p>STATUS — {{ item().size }}</p>
    <h2>🚀 {{ item().name }}</h2>
  `,
})
export class OrderComponent {
  item = input.required<{ name: string; size: string; stock: number }>();
}
