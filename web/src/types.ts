export interface Option {
  option: string;
  name: string;
  description: string;
  costImpact: number;
  savedValue?: number;
  netValue?: number;
  cashDeferred?: number;
  cashSaved?: number;
  movedUnits?: number;
  recoveredUnits?: number;
  tradeOff?: string;
  savedBaskets?: number;
  horizonBasketChange?: number;
  recommended: boolean;
}
export interface Blocker {
  issueUid: string;
  status: string;
  type: string;
  title: string;
  componentId: string;
  affectedBaskets: string[];
  affectedOrders: number;
  valueAtRisk: number;
  options: Option[];
  alertDate?: string;
  rank?: number;
  netValue?: number;
  purchaseOrderIds?: string[];
  units?: number;
}
export interface BlockerDetail extends Blocker {
  lines?: {
    purchaseOrderId: string;
    arrival: string;
    quantity: number;
    needed: number;
    unneeded: number;
  }[];
  lots?: {
    lotUid: string;
    expirationDate: string;
    units: number;
    value: number | null;
  }[];
  rootCause: string;
  impact: string;
  affectedOrderList: {
    orderId: string;
    customer: string;
    basket: string;
    qty: number;
    requestedShipDate: string;
    value: number;
  }[];
}
export interface Basket {
  productId: string;
  name: string;
  basketsDue: number;
  packableNow: number;
  packableInHorizon: number;
  shortfall: number;
  valueAtRisk: number;
  bottleneck: {
    componentId: string;
    name: string;
    reason: string;
    detail: string;
  } | null;
  components: {
    componentId: string;
    qtyPerBasket: number;
    eligibleNow: number;
    inboundInHorizon: number;
    excluded: { reason: string; qty: number }[];
  }[];
}
export interface Headline {
  packReadyToday?: number;
  basketsDueThisWeek?: number;
  wasteValue?: number;
  wasteUnits?: number;
  unneededPoValue?: number;
  valueAtRisk?: number;
}
export interface Plan {
  planDate?: string;
  snapshotDate?: string;
  headline?: Headline;
  decisions?: Blocker[];
  decisionCounts?: { total: number };
  demand?: {
    openOrders: number;
    forecastNet: number;
    horizonEnd: string;
    throughHorizon?: { horizonEnd: string };
  };
  asOf: string;
  horizonDays: number;
  planVersion: string;
  totals: {
    ordersDue: number;
    ordersPackable: number;
    basketsDue: number;
    basketsPackableNow: number;
    basketsPackableInHorizon: number;
    valueDue: number;
    valueAtRisk: number;
  };
  baskets: Basket[];
  blockers: Blocker[];
}
export interface PickList {
  planVersion: string;
  lines: {
    lotUid: string;
    lotNumber: string;
    componentId: string;
    componentName: string;
    qty: number;
    zone: string;
    basketProductId: string;
    salesOrderId: string;
    salesOrderLineId: string;
  }[];
}
export interface Graph {
  nodes: {
    id: string;
    type: "shipment" | "component" | "basket" | "order" | "value";
    label: string;
    value: number;
  }[];
  edges: { from: string; to: string; label: string }[];
  valueAtRisk: number;
}
export interface Simulation {
  policy: "none" | "recommended";
  days: {
    date: string;
    basketsPacked: number;
    expectedBasketsPacked?: number;
    ordersShippedOnTime: number;
    ordersLate: number;
    valueShippedOnTime: number;
    valueLost: number;
  }[];
  totals: Record<string, number>;
}
export interface Decision {
  issueUid: string;
  option: string;
  status: string;
  reservations: number;
  pickListLines: number;
  planVersion: string;
  replayed: boolean;
}
export interface Lot {
  uid: string;
  lotNumber: string;
  locationId: string;
  available: number;
  expirationDate: string | null;
  daysLeft: number | null;
  eligible?: boolean;
  reason?: string | null;
}
export interface Lots {
  item: string;
  asOf: string;
  minDays: number;
  lots: Lot[];
}
export interface NextLot {
  item: string;
  asOf: string;
  minDays: number;
  lot: Lot | null;
  skipped: { uid: string; expirationDate: string; reason: string }[];
  message?: string;
}
