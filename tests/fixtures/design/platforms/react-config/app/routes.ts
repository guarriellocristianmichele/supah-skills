import { type RouteConfig, index, layout, prefix, route } from "@react-router/dev/routes";

import { accountRoutes } from "./account/routes";
import { partner } from "./partner";

export default [
  index("routes/home.tsx"),
  route("prices", "./pages/pricing.tsx"),
  // route("offers", "./pages/offers.tsx"),
  layout("./layouts/shop.tsx", [
    ...prefix("orders", [
      index("./pages/orders.tsx"),
      route("archive", "./pages/orders.tsx", { id: "orders-archive" }),
      route(":id", "./pages/order.tsx"),
    ]),
  ]),
  route("help", "./pages/help.tsx", { id: "help" }, [
    index("./pages/help-home.tsx"),
    route("topics", "./pages/topics.tsx", [route(":topic", "./pages/topic.tsx")]),
  ]),
  ...prefix("account", accountRoutes),
  route("shop", "./routes/to-orders.ts"),
  route(`partners/${partner()}`, "./pages/partner.tsx"),
] satisfies RouteConfig;
