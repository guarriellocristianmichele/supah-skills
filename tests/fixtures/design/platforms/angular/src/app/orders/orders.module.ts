import { NgModule } from '@angular/core';
import { SharedModule } from '../shared/shared.module';
import { OrderDetailComponent } from './order-detail.component';
import { OrderFiltersComponent } from './order-filters.component';
import { OrderListComponent } from './order-list.component';
import { OrdersRoutingModule } from './orders-routing.module';

@NgModule({
  declarations: [OrderListComponent, OrderDetailComponent, OrderFiltersComponent],
  imports: [SharedModule, OrdersRoutingModule],
})
export class OrdersModule {}
