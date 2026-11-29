/* All assets and API requests stay on this origin. Credentials are not persisted. */
"use strict";
const application = document.getElementById("application");
const statusLine = document.getElementById("status");
const download = document.getElementById("download");
const warnings = document.getElementById("warnings");
let generation = 0;

async function selectApplication() {
  const selected = application.value;
  const current = ++generation;
  statusLine.textContent = "Reading compiled routes...";
  document.getElementById("swagger-ui").replaceChildren();
  warnings.hidden = true;
  download.hidden = true;
  const specURL = new URL("openapi.json", location.href);
  specURL.searchParams.set("app", selected);
  try {
    const response = await fetch(specURL, {credentials: "same-origin", cache: "no-store"});
    const spec = await response.json();
    if (current !== generation) return;
    if (!response.ok) throw new Error(spec.message || spec.error || `HTTP ${response.status}`);
    const count = Object.values(spec.paths).reduce((sum, methods) => sum + Object.keys(methods).length, 0);
    statusLine.textContent = `${count} operations from ${spec.info.title}`;
    download.href = specURL;
    download.hidden = false;
    const notes = spec["x-restdocs-warnings"] || [];
    warnings.querySelector("ul").replaceChildren(...notes.map(note => {
      const item = document.createElement("li");
      item.textContent = note;
      return item;
    }));
    warnings.hidden = notes.length === 0;
    const pageURL = new URL(location.href);
    pageURL.searchParams.set("app", selected);
    history.replaceState(null, "", pageURL);
    window.ui = SwaggerUIBundle({
      spec, dom_id: "#swagger-ui", deepLinking: true,
      presets: [SwaggerUIBundle.presets.apis], layout: "BaseLayout",
      validatorUrl: null, persistAuthorization: false, withCredentials: true,
      defaultModelsExpandDepth: -1, displayRequestDuration: true,
      requestInterceptor(request) {
        if (new URL(request.url, location.href).origin !== location.origin) {
          throw new Error("Only requests to this origin are allowed.");
        }
        request.credentials = "same-origin";
        return request;
      }
    });
  } catch (error) {
    if (current === generation) statusLine.textContent = `Cannot load documentation: ${error.message}`;
  }
}

application.addEventListener("change", selectApplication);
(async () => {
  try {
    const response = await fetch(new URL("apps", location.href), {credentials: "same-origin", cache: "no-store"});
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const apps = await response.json();
    for (const app of apps) {
      const option = document.createElement("option");
      option.value = app.path;
      option.textContent = `${app.path} (${app.dispatchClass})`;
      application.append(option);
    }
    const requested = new URL(location.href).searchParams.get("app");
    if (apps.some(app => app.path === requested)) application.value = requested;
    if (apps.length) await selectApplication();
    else statusLine.textContent = "No enabled REST applications are visible in this namespace.";
  } catch (error) {
    statusLine.textContent = `Cannot read application registry: ${error.message}`;
  }
})();
