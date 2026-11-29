import { readFileSync } from "node:fs";
import type { Plugin } from "vite";
import type { Plan, BlockerDetail, PickList, Decision } from "../src/types";

const read = <T>(name: string): T =>
  JSON.parse(readFileSync(new URL(`./${name}.json`, import.meta.url), "utf8"));

/** Development-only HTTP adapter. Never included in the static application. */
export function fixtureServer(): Plugin {
  return {
    name: "basketready-fixtures",
    configureServer(server) {
      // Each browser session has independent decisions, so parallel reviews do not collide.
      const sessions = new Map<
        string,
        {
          plan: Plan;
          pick: PickList;
          stale: boolean;
          results: Map<string, Decision>;
        }
      >();
      server.middlewares.use(async (req, res, next) => {
        const url = new URL(req.url || "/", "http://localhost");
        if (!url.pathname.startsWith("/api/basketready/v1/")) return next();
        let id = req.headers.cookie?.match(/br_fixture=([a-z0-9-]+)/)?.[1];
        if (!id || !sessions.has(id)) {
          id = crypto.randomUUID();
          res.setHeader(
            "Set-Cookie",
            `br_fixture=${id}; HttpOnly; SameSite=Strict; Path=/`,
          );
          sessions.set(id, {
            plan: read(new URL(req.headers.referer || "/", "http://localhost").searchParams.get("scenario") === "monday" ? "pack-plan-v2" : "pack-plan"),
            pick: read("pick-list"),
            stale: true,
            results: new Map(),
          });
        }
        const state = sessions.get(id)!;
        const send = (data: unknown, status = 200) => {
          res.statusCode = status;
          res.setHeader("Content-Type", "application/json");
          res.setHeader("Cache-Control", "no-store");
          res.end(JSON.stringify(data));
        };
        const path = url.pathname.replace("/api/basketready/v1", "");
        if (path === "/pack-plan") return send(state.plan);
        if (path === "/summary") return send(read("summary"));
        if (path === "/pick-list") return send(state.pick);
        if (path === "/simulate")
          return send(
            read(
              url.searchParams.get("policy") === "recommended"
                ? "simulate-recommended"
                : "simulate-none",
            ),
          );
        if (path === "/lots" || path === "/lots/next") {
          if (url.searchParams.get("item") !== "PART004")
            return send(
              {
                error: "fixture-item",
                message:
                  "This review fixture covers PART004. Use the live API to look up other components.",
              },
              400,
            );
          return send(read(path === "/lots" ? "lots" : "lots-next"));
        }
        const uid = decodeURIComponent(path.split("/")[2] || "");
        const entries = state.plan.decisions ?? state.plan.blockers;
        const blocker = entries.find((b) => b.issueUid === uid);
        if (path === "/graph") {
          const match = entries.find(
            (b) =>
              b.issueUid === url.searchParams.get("issueUid") ||
              b.componentId === url.searchParams.get("componentId"),
          );
          return match
            ? send(read("graph-" + match.componentId))
            : send({ error: "not-found", message: "Unknown blocker" }, 404);
        }
        if ((path.startsWith("/blockers/") || path.startsWith("/decisions/")) && blocker) {
          if (!path.endsWith("/decide"))
            return send({ ...read<BlockerDetail>(uid), ...blocker });
          if (req.method !== "POST")
            return send({ error: "method", message: "POST required" }, 405);
          try {
            let body = "";
            for await (const chunk of req) {
              body += chunk;
              if (body.length > 4096)
                return send(
                  { error: "body", message: "Request too large" },
                  413,
                );
            }
            const request = JSON.parse(body);
            const option = blocker.options.find(
              (o) => o.option === request.option,
            );
            if (!option)
              return send(
                {
                  error: "invalid-option",
                  message: "Choose an available option",
                },
                400,
              );
            const key = uid + ":" + option.option;
            if (state.results.has(key))
              return send({ ...state.results.get(key), replayed: true });
            if (state.stale || request.planVersion !== state.plan.planVersion) {
              if (state.stale) {
                state.stale = false;
                state.plan.planVersion = "fixture-v2";
                state.pick.planVersion = "fixture-v2";
              }
              return send({ error: "stale-plan", currentPlanVersion: state.plan.planVersion }, 409);
            }
            if (blocker.status === "closed")
              return send(
                {
                  error: "closed",
                  message: "This blocker is already resolved",
                },
                400,
              );
            let left = option.savedBaskets ?? 0;
            const affected = state.plan.baskets.filter((b) =>
              blocker.affectedBaskets.includes(b.productId),
            );
            const riskTotal = affected.reduce(
              (sum, b) => sum + b.valueAtRisk,
              0,
            );
            const saved = Math.min(option.savedValue ?? 0, riskTotal);
            for (const basket of affected) {
              const extra = Math.min(
                left,
                basket.basketsDue - basket.packableNow,
              );
              left -= extra;
              basket.packableNow += extra;
              basket.packableInHorizon = Math.max(
                basket.packableNow,
                basket.packableInHorizon,
              );
              basket.shortfall = basket.basketsDue - basket.packableInHorizon;
              basket.valueAtRisk = Math.round(100 * Math.max(
                0,
                basket.valueAtRisk -
                  (saved * basket.valueAtRisk) / (riskTotal || 1),
              )) / 100;
              if (basket.packableNow === basket.basketsDue)
                basket.bottleneck = null;
              for (const line of state.pick.lines.filter(
                (l) => l.basketProductId === basket.productId,
              )) {
                const component = basket.components.find(
                  (c) => c.componentId === line.componentId,
                )!;
                line.qty += extra * component.qtyPerBasket;
                component.eligibleNow += extra * component.qtyPerBasket;
              }
            }
            const t = state.plan.totals;
            t.basketsPackableNow = state.plan.baskets.reduce(
              (sum, b) => sum + b.packableNow,
              0,
            );
            t.basketsPackableInHorizon = state.plan.baskets.reduce(
              (sum, b) => sum + b.packableInHorizon,
              0,
            );
            t.valueAtRisk = Math.round((t.valueAtRisk - saved) * 100) / 100;
            t.ordersPackable = Math.min(
              t.ordersDue,
              t.ordersPackable + Math.floor(((option.savedBaskets ?? 0) - left) / 13),
            );
            blocker.status = "closed";
            if (state.plan.headline) {
              state.plan.headline.packReadyToday = t.basketsPackableNow;
              state.plan.headline.valueAtRisk = t.valueAtRisk;
            }
            state.plan.planVersion = `fixture-v${state.results.size + 3}`;
            state.pick.planVersion = state.plan.planVersion;
            const result: Decision = {
              issueUid: uid,
              option: option.option,
              status: "closed",
              reservations: affected.length * 3,
              pickListLines: affected.length * 3,
              planVersion: state.plan.planVersion,
              replayed: false,
            };
            state.results.set(key, result);
            return send(result);
          } catch {
            return send(
              { error: "invalid-json", message: "Invalid decision body" },
              400,
            );
          }
        }
        send({ error: "not-found", message: "Unknown fixture endpoint" }, 404);
      });
    },
  };
}
