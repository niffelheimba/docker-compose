const { createServer } = require("node:http");
const { readFileSync } = require("node:fs");
const Database = require("better-sqlite3");
const { load } = require("js-yaml");

const metricName = "gatus_results_endpoint_success";
const extraLabels = ["kuma_id", "probe_host", "probe_site", "service_id", "target_host"];
const { endpoints } = load(readFileSync("/app/alert-inventory.yaml", "utf8"));
const monitors = endpoints.map((endpoint) => {
  const { name, group, interval } = endpoint;
  const gatusKey = `${group}_${name}`.toLowerCase().replace(/[ .]/g, "-");
  const tag = name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  const labels = { group, key: gatusKey, name, type: "HTTP" };
  for (const label of extraLabels) labels[label] = endpoint["extra-labels"]?.[label] ?? "";
  return {
    tag,
    labels: Object.entries(labels).map(([key, value]) => `${key}=${JSON.stringify(String(value))}`).join(","),
    maxAgeSeconds: interval === "24h" ? 27 * 3600 : 5 * 60,
  };
});
if (monitors.length !== 21 || new Set(monitors.map(({ tag }) => tag)).size !== monitors.length) {
  throw new Error("Expected exactly 21 distinct Northlake checks");
}

const db = new Database("/app/database/kener.sqlite.db", { readonly: true, fileMustExist: true, timeout: 2000 });
const latest = db.prepare(`
  SELECT d.timestamp, d.status FROM monitors AS m
  JOIN monitoring_data AS d ON d.monitor_tag = m.tag
  WHERE m.tag = ? AND m.status = 'ACTIVE' AND d.type IN ('REALTIME', 'ERROR', 'TIMEOUT')
  ORDER BY d.timestamp DESC LIMIT 1
`);

const scrape = db.transaction(() => {
  const now = Math.floor(Date.now() / 1000);
  const lines = monitors.map(({ tag, labels, maxAgeSeconds }) => {
    const sample = latest.get(tag);
    if (!sample || !["UP", "DOWN", "DEGRADED"].includes(sample.status) || now - sample.timestamp > maxAgeSeconds) {
      throw new Error(`No recent probe sample for ${tag}`);
    }
    return `${metricName}{${labels}} ${sample.status === "UP" ? 1 : 0}`;
  });
  return [
    `# HELP ${metricName} Latest Kener probe result, using existing Northlake alert labels.`,
    `# TYPE ${metricName} gauge`,
    ...lines,
    "# HELP northlake_kener_metrics_exporter_info Kener is the source of the Northlake availability metrics.",
    "# TYPE northlake_kener_metrics_exporter_info gauge",
    "northlake_kener_metrics_exporter_info 1",
    "",
  ].join("\n");
});

createServer((request, response) => {
  if (request.method !== "GET" || request.url !== "/metrics") {
    response.writeHead(404).end();
    return;
  }
  const headers = { "Content-Type": "text/plain; version=0.0.4; charset=utf-8" };
  try {
    const body = scrape();
    response.writeHead(200, headers).end(body);
  } catch {
    // Fail the scrape so the existing collector rule detects missing or stale checks.
    response.writeHead(503, headers).end("Kener probe results unavailable\n");
  }
}).listen(8080, "0.0.0.0");
