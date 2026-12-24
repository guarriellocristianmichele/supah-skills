import { Outlet } from "react-router";

import { Cart } from "../components/cart";

export default function Shop() {
  return (
    <>
      <Cart />
      <Outlet />
    </>
  );
}
