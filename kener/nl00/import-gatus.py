#!/usr/bin/env python3
"""Import the Northlake Gatus check definitions into a new Kener v4 instance."""

import argparse
import json
import os
import re
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

import yaml

GROUP_ORDER = ("Northlake 00", "Northlake 10", "Game Servers", "Domain Registration")
GROUP_MONITORS = {
    "Northlake 00": ("nl00-cloud", "nl00 · Cloud"),
    "Northlake 10": ("nl10-home", "nl10 · Home"),
    "Domain Registration": ("domain-registration", "Domain Registration"),
}
SCHEDULES = {"45s": "* * * * *", "60s": "* * * * *", "24h": "0 0 * * *"}


def make_monitor(endpoint):
    name = endpoint["name"]
    conditions = []
    for condition in endpoint["conditions"]:
        status = re.fullmatch(r"\[STATUS\] (>=|<=|==|!=) (\d{3})", condition)
        hours = re.fullmatch(r"\[BODY\]\.remaining_hours > (\d+)", condition)
        if status:
            operator, code = status.groups()
            operator = {"==": "===", "!=": "!=="}.get(operator, operator)
            conditions.append(f"statusCode {operator} {code}")
        elif condition == "[BODY].healthy == true":
            conditions.append("JSON.parse(responseRaw).healthy === true")
        elif hours:
            conditions.append(f"JSON.parse(responseRaw).remaining_hours > {hours[1]}")
        else:
            raise ValueError(f"Unsupported condition for {name}: {condition}")

    checks = " && ".join(conditions)
    evaluator = (
        "async function (statusCode, responseTime, responseRaw) {\n"
        "  let healthy = false;\n"
        f"  try {{ healthy = {checks}; }} catch {{ /* Invalid probe body is down. */ }}\n"
        '  return { status: healthy ? "UP" : "DOWN", latency: responseTime };\n'
        "}"
    )
    client = endpoint.get("client", {})
    return {
        "tag": re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-"),
        "name": name,
        "category_name": endpoint["group"],
        "monitor_type": "API",
        "status": "ACTIVE",
        "cron": SCHEDULES[endpoint["interval"]],
        "default_status": "DOWN",
        "type_data": {
            "url": endpoint["url"],
            "method": "GET",
            "timeout": int(client["timeout"].removesuffix("s")) * 1000,
            "allowSelfSignedCert": client.get("insecure", False),
            "follow_redirects": not client.get("ignore-redirect", False),
            "max_redirects": 10,
            "eval": evaluator,
        },
    }


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def group_page_monitors(monitors):
    groups = []
    page_tags = []
    for category in GROUP_ORDER:
        tags = [monitor["tag"] for monitor in monitors if monitor["category_name"] == category]
        if category not in GROUP_MONITORS:
            page_tags.extend(tags)
            continue
        if len(tags) < 2:
            raise ValueError(f"{category} needs at least two checks for a Kener group")
        tag, name = GROUP_MONITORS[category]
        groups.append({
            "tag": tag,
            "name": name,
            "category_name": category,
            "monitor_type": "GROUP",
            "status": "ACTIVE",
            "cron": "* * * * *",
            "default_status": "DOWN",
            "type_data": {
                "monitors": [{"tag": member, "weight": 1 / len(tags)} for member in tags],
                "executionDelay": 50000,
                "latencyCalculation": "AVG",
                "memberDisplay": "INLINE",
            },
        })
        page_tags.append(tag)
    return groups, page_tags


def import_monitors(origin, key, monitors, title, description, stage_groups):
    opener = build_opener(NoRedirects())

    def request(method, path, body=None, allow_missing=False):
        data = json.dumps(body).encode() if body is not None else None
        headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
        try:
            with opener.open(Request(origin + "/api/v4" + path, data, headers, method=method), timeout=20) as response:
                return json.load(response)
        except HTTPError as error:
            if allow_missing and error.code == 404:
                return None
            raise SystemExit(f"{method} {path}: HTTP {error.code}: {error.read().decode()}") from error

    groups, tags = group_page_monitors(monitors)
    home = request("GET", "/pages/~home")["page"]
    for monitor in [*monitors, *groups]:
        tag = monitor["tag"]
        existing = request("GET", f"/monitors/{tag}", allow_missing=True)
        if existing is None:
            request("POST", "/monitors", monitor)
        else:
            current = existing["monitor"]
            settings = {key: value for key, value in monitor.items() if key != "type_data"}
            expected_type_data = dict(monitor["type_data"])
            # Kener v4 masks the path and query in URL readback.
            if "url" in expected_type_data:
                url = urlsplit(expected_type_data["url"])
                expected_type_data["url"] = f"{url.scheme}://{url.netloc}/********"
            differences = [field for field, value in settings.items() if current.get(field) != value]
            differences.extend(
                f"type_data.{field}" for field, value in expected_type_data.items()
                if current["type_data"].get(field) != value
            )
            if differences:
                raise SystemExit(f"Monitor {tag} already exists with different settings: {', '.join(differences)}")

    if stage_groups:
        print(f"Verified {len(monitors)} checks and staged {len(groups)} groups; home page unchanged.")
        return

    attached_tags = [item["monitor_tag"] for item in sorted(home["monitors"], key=lambda item: item["position"])]
    if (attached_tags, home["page_title"], home["page_header"], home["page_subheader"]) != (
        tags, title, title, description
    ):
        request("PATCH", "/pages/~home", {
            "page_title": title, "page_header": title, "page_subheader": description, "monitors": tags
        })
    print(f"Configured {len(monitors)} checks under {len(tags)} home-page entries.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("--origin", default="http://localhost:13000")
    parser.add_argument("--dry-run", action="store_true", help="Validate and print the inventory without API writes")
    parser.add_argument("--stage-groups", action="store_true", help="Create groups without changing the home page")
    args = parser.parse_args()
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    endpoints = sorted(config["endpoints"], key=lambda endpoint: GROUP_ORDER.index(endpoint["group"]))
    monitors = [make_monitor(endpoint) for endpoint in endpoints]
    if len(monitors) != 21 or len({monitor["tag"] for monitor in monitors}) != 21:
        raise SystemExit("Expected 21 distinct Northlake monitoring checks")
    if args.dry_run:
        for monitor in monitors:
            print(f'{monitor["category_name"]}: {monitor["name"]} ({monitor["cron"]})')
        return

    origin = urlsplit(args.origin)
    if origin.scheme != "https" and (
        origin.scheme != "http" or origin.hostname not in {"localhost", "127.0.0.1", "::1"}
    ):
        parser.error("Use an HTTPS origin or a loopback HTTP address")
    key = os.environ.get("KENER_API_KEY", "").strip()
    if not key:
        parser.error("Set KENER_API_KEY before importing")
    import_monitors(
        args.origin.rstrip("/"), key, monitors, config["ui"]["title"], config["ui"]["description"], args.stage_groups
    )


if __name__ == "__main__":
    main()
