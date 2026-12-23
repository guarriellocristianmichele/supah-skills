import { Component, input } from "@angular/core";

@Component({
  selector: "app-orders",
  template: `
    <h1 [class]="'bg-gradient-to-r from-pink-500 bg-clip-text'">Orders</h1>
    <div [ngClass]="{'transition-all': late(), 'p-4': count() > 3}">{{ due() }}</div>
    <a [class.from-purple-500]="count() > 3" [class.to-blue-500]="count() > 3">{{ name() }}</a>
  `,
})
export class OrdersComponent {
  late = input(false);
  count = input(0);
}
