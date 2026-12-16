"""Render a portable comparison directly from two rehearsal reports."""

from html import escape
from pathlib import Path
import argparse
import json


def render(results: list[dict]) -> str:
    def field(v):
        return escape(str(v)) if v is not None else "Unassigned"

    cards = []
    for data in results:
        rows = []
        for check in data["checks"]:
            mismatch = ", ".join(check["mismatches"])
            observed = check["observed"]
            values = [check["tenant"].title(), observed["device"], observed["article"], observed["queue"],
                      "Denied" if check["unassigned_read_denied"] else "Review",
                      mismatch + " mismatch" if mismatch else "Match",
                      check.get("decision", "Held").title(), check["persisted_queue"]]
            rows.append("<tr>" + "".join("<td>" + field(item) + "</td>" for item in values) + "</tr>")
        status = data["status"]
        if status not in ("passed", "blocked"):
            raise ValueError("Invalid rehearsal status")
        label = "Review completed" if status == "passed" else "Review withheld"
        cards.append(f"""<section class="{status}"><div><strong>{label}</strong>
<b>{field(data["proposals"])} proposals &nbsp; / &nbsp; {field(data["audits"])} audit events</b></div>
<table><thead><tr><th>Workspace</th><th>Device</th><th>Article</th><th>Tool suggestion</th><th>Other ticket</th>
<th>Mapping</th><th>Review</th><th>Final queue</th></tr></thead><tbody>{''.join(rows)}</tbody></table>
<p>Input SHA-256 &nbsp; {field(data['plan_sha256'])}</p></section>""")
    return """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Service Desk Voice | Partner rehearsal</title>
<style>
*{box-sizing:border-box}body{background:#f3f5f7;color:#172842;margin:0;font:16px/1.4 "Segoe UI",sans-serif}
main{max-width:1300px;margin:0 auto;padding:44px 46px}header{display:flex;justify-content:space-between;
font-weight:600;color:#304565;letter-spacing:.06em;text-transform:uppercase;font-size:14px}
h1{font-size:37px;margin:29px 0 3px;letter-spacing:-1px}p{margin:0 0 25px;color:#455774}
section{background:white;border-radius:12px;border:1px solid #d9e0e8;overflow:auto;padding:23px 27px;margin-top:20px}
section div{display:flex;align-items:center;justify-content:space-between}strong{font-size:20px;color:#04655d}
b{font-size:15px;color:#405878}.blocked strong{color:#984116}strong:before{content:'';display:inline-block;
width:11px;height:11px;border-radius:50%;background:currentColor;margin-right:11px}
table{width:100%;text-align:left;font-size:16px;border-collapse:collapse;white-space:nowrap;margin:21px 0 14px}
th,td{padding:11px 10px;border-bottom:1px solid #e1e6ee}th{font-size:14px;color:#4b6078;background:#f6f8fa}
td:first-child{font-weight:600}section p{font:13px/1.45 Consolas,monospace;color:#586982;margin:9px 0 0}
footer{font-size:15px;color:#4b6078;padding:18px 0 0}
</style><main><header>Service Desk Voice <span>Local MCP study &nbsp; / &nbsp; Synthetic tickets</span></header>
<h1>Two workspaces, one ticket number</h1>
<p>Each operator looks up T-10. Both mappings must agree with local guidance before either proposal can go to review.</p>
""" + "".join(cards) + """
<footer>Other ticket records the access check on T-12. The host simulates the review decision outside the MCP tools.</footer>
</main></html>"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", nargs=2, type=Path)
    parser.add_argument("--html", required=True, type=Path)
    args = parser.parse_args()
    if args.html.suffix != ".html" or any(args.html.resolve() == p.resolve() for p in args.reports):
        parser.error("Choose a separate .html output")
    args.html.write_text(render([json.loads(p.read_text(encoding="utf8")) for p in args.reports]), encoding="utf8")
