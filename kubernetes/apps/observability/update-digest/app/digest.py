"""Weekly Renovate/Flux summary posted to ntfy. Stdlib only."""
import json, os, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone

REPO = os.environ["REPO"]
GH = "https://api.github.com"


def get(url):
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json", "User-Agent": "update-digest"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def search(q):
    return get(f"{GH}/search/issues?per_page=100&q=" + urllib.parse.quote(q))["items"]


def vm(query):
    url = os.environ["VM_URL"] + "/api/v1/query?query=" + urllib.parse.quote(query)
    try:
        res = get(url)["data"]["result"]
        return [(r["metric"], r["value"][1]) for r in res]
    except Exception as e:  # report, don't fail the digest
        return e


since = (datetime.now(timezone.utc) - timedelta(days=7)).strftime("%Y-%m-%d")
merged = search(f"repo:{REPO} is:pr is:merged author:app/renovate merged:>={since}")
waiting = search(f"repo:{REPO} is:pr is:open author:app/renovate")

lines = [f"Automerged this week ({len(merged)}):"]
lines += [f"  • {p['title']}" for p in merged] or ["  (none)"]
lines += ["", f"Waiting for manual review ({len(waiting)}):"]
lines += [f"  • #{p['number']} {p['title']}" for p in waiting] or ["  (none)"]

not_ready = vm('flux_resource_info{ready!="True", suspended="False"}')
lines.append("")
if isinstance(not_ready, Exception):
    lines.append(f"Flux status unknown: {not_ready}")
elif not_ready:
    lines.append(f"⚠ Flux not ready ({len(not_ready)}):")
    lines += [f"  • {m.get('kind')}/{m.get('exported_namespace', m.get('namespace', '?'))}/{m.get('name')}" for m, _ in not_ready]
else:
    lines.append("✓ All Flux resources ready")

trouble = bool(not_ready) or isinstance(not_ready, Exception)
req = urllib.request.Request(
    os.environ["NTFY_URL"],
    data="\n".join(lines).encode(),
    method="POST",
    headers={
        "Authorization": "Bearer " + os.environ["NTFY_TOKEN"],
        "Title": f"Weekly updates: {len(merged)} merged, {len(waiting)} waiting",
        "Tags": "warning" if trouble else "package",
        "Priority": "default" if (trouble or waiting) else "low",
    },
)
urllib.request.urlopen(req, timeout=30).read()
print("\n".join(lines))
