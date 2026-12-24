import { Component } from '@angular/core';

@Component({ standalone: false, templateUrl: 'order-list.component.html', styleUrls: ['order-list.component.scss'] })
export class OrderListComponent {
  protected readonly orders = [{ id: 1042, customer: 'Ada Rossi', open: true }];
}
