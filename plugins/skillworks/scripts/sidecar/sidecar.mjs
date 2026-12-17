import { checkoutOf } from "../checkouts/checkout.mjs";

export function mainCheckoutOf(where) {
  const checkout = checkoutOf(where);
  if (checkout === undefined) throw new Error(`${where} is in no git repo`);
  return checkout.main;
}

export function sidecarOf(where) {
  return `${mainCheckoutOf(where)}-skillworks`;
}
