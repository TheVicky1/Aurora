"""Check the synthetic Explorer release against an explicitly supplied origin."""

import argparse
import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[1]
G6 = "/api/v1/assessments/g6"
MAX_RESPONSE = 512 * 1024


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def check(origin):
    opener = build_opener(NoRedirect())

    def request(path, expected, body=None, mime="application/json"):
        data = None if body is None else json.dumps(body).encode()
        headers = {"Accept": mime}
        if data is not None:
            headers["Content-Type"] = "application/json"
        try:
            response = opener.open(Request(origin + path, data=data, headers=headers), timeout=15)
        except HTTPError as error:
            response = error
        with response:
            if response.status != expected:
                raise ValueError(f"{path}: expected HTTP {expected}, got {response.status}")
            if response.headers.get_content_type() != mime:
                raise ValueError(f"{path}: unexpected content type")
            if mime == "text/html":
                return None
            raw = response.read(MAX_RESPONSE + 1)
            if len(raw) > MAX_RESPONSE:
                raise ValueError(f"{path}: response exceeds the smoke-test budget")
            return json.loads(raw)

    fixture_dir = ROOT / "apps/web/src/lib/explorer/fixtures"
    fixtures = json.loads((fixture_dir / "synthetic-g6-http.json").read_text())
    request("/explorer", 200, mime="text/html")
    if request(G6 + "/capabilities", 200) != fixtures["capabilities"]:
        raise ValueError("G6 capability catalog differs from the reviewed fixture")
    for name in ("SYNTHETIC-G6-ALPHA", "SYNTHETIC-G6-STEEP", "SYNTHETIC-G6-NODATA"):
        case = fixtures["cases"][name]
        if request(G6 + "/candidates/evaluate", 200, case["request"]) != case["response"]:
            raise ValueError(f"G6 result differs from the reviewed fixture: {name}")

    for route, filename in (
        ("/api/missions/analyze", "synthetic-m4-request.json"),
        ("/api/missions/simulate", "synthetic-m5-scenario.json"),
    ):
        body = request(route, 503, json.loads((fixture_dir / filename).read_text()))
        if body.get("error") != "CAPABILITY_UNAVAILABLE" or "result" in body:
            raise ValueError(f"{route}: expected typed public execution denial")

    result = request("/api/explorer/mobility", 503, {})
    if result.get("error") != "CAPABILITY_UNAVAILABLE":
        raise ValueError("Public G7 execution did not return the expected denial")
    planner = json.loads(
        (ROOT / "packages/shared-contracts/fixtures/simulation-request.valid.json").read_text()
    )
    if request("/api/v1/simulations", 503, planner).get("detail", {}).get("code") != "capability_unavailable":
        raise ValueError("Public Planner execution did not return the expected denial")
    request("/api/v1/mobility/capabilities", 404)
    request("/api/v1/simulation/scenarios/simulate", 404, {})
    request("/api/v1/simulation/scenarios/export/json", 404, {})
    request("/api/missions/export", 422, {})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin", help="HTTPS origin of the deployed Explorer")
    parser.add_argument("--allow-loopback-http", action="store_true", help="Test locally")
    args = parser.parse_args()
    try:
        url = urlsplit(args.origin)
        local = args.allow_loopback_http and url.scheme == "http" and url.hostname == "127.0.0.1"
        if (url.scheme != "https" and not local) or not url.hostname or any(
            (url.username, url.password, url.path not in ("", "/"), url.query, url.fragment)
        ):
            parser.error("Supply a bare HTTPS origin or explicitly enabled loopback HTTP origin.")
        check(args.origin.rstrip("/"))
    except (OSError, ValueError, TypeError, AttributeError) as error:
        parser.exit(1, f"Explorer smoke check failed: {error}\n")
    print("PASS: Explorer, synthetic G6 outcomes and public execution boundaries.")


if __name__ == "__main__":
    main()
