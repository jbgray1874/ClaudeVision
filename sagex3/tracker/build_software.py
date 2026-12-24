"""
The other AI and software work, for the Tracker email's management overview (24 Dec 2026).

James (24 Dec): "we should add all Jiras' into this.. estimating, creative and technical design also. so, it's a
management overview"; "the tracker on the html page stays just sage x3 but the overall update is ai / software wide. and
we then create a second page html page when we move to the new server with all of the AI / software updates updating
every day".

So this list is kept apart from tracker_items.json: the Tracker page, its exports and Acuity's copy never read it. Only
the email does (tracker_digest.py), and it leaves it out of any copy that goes outside SDI.

It holds every Jira ticket that isn't on the Tracker page, by work stream:
  Estimating        epic SCRUM-1 and its tickets, and the estimating tickets with no epic
  Creative Design   epic SCRUM-11 and its tickets, and that team's tickets with no epic
  Technical Design  the whole of the SDI project (Design Vault, CAD, SOLIDWORKS), and its first tickets in SCRUM
  SDI Apps          epic SCRUM-123 and its tickets
  New server        the finished server tickets (the open ones are on the Tracker page)
A ticket with tickets under it is a heading: listed in "headings", not counted, so no work is counted twice.

    python build_software.py --jira <jira.json> --names <PRIVATE patterns.json> --read "2026-12-24 17:27"

--jira   every Jira ticket of both projects: a JSON list of {key, title, status, assignee, parent, updated}
--names  PRIVATE (not in git): [regex, replacement] pairs that take customer, supplier, staff and server names out of
         the titles, since this file is in git. Without it the build stops.
"""
import argparse
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
JIRA_URL = "https://wearesdi.atlassian.net/browse/"
ROOTS = {"SCRUM-1": "Estimating", "SCRUM-11": "Creative Design", "SCRUM-123": "SDI Apps", "SCRUM-3": "Technical Design",
         "SCRUM-99": "New server", **{f"SCRUM-{n}": "New server" for n in range(278, 286)}}
BY_KEY = {"SCRUM-187": "SDI Apps"}                 # no epic: the Same Day (SDI Live) page
TEAM = {"muhammad yazir": "Creative Design"}       # no epic: the ticket's team, from who holds it
OTHER = "Estimating"                               # no epic and nobody named: the estimating engine's own tickets
NOT_WORK = {"SCRUM-14", "SCRUM-146", "SCRUM-421", "SDI-29"}     # a meeting, a course, a note, a test ticket
STATUS = {"Backlog": "To Do"}
ORDER = ["Estimating", "Creative Design", "Technical Design", "SDI Apps", "New server"]


def num(k):
    p, n = k.split("-")
    return p, int(n)


def build(rows, tracker, names):
    j = {r["key"]: r for r in rows}
    on_page = {i.get("jira") or i["id"] for i in tracker} | {i["id"] for i in tracker}
    parents = {r["parent"] for r in rows if r.get("parent")}
    headings = {k for k in j if k in parents or k in ROOTS}

    def chain(k):
        out = [k]
        while j.get(out[-1], {}).get("parent") and len(out) < 9:
            out.append(j[out[-1]]["parent"])
        return out

    def clean(t):
        for pat, rep in names:
            t = re.sub(pat, rep, t)
        return re.sub(r"\s{2,}", " ", t).strip(" -")

    items, left = [], []
    for k in sorted(j, key=num):
        r, up = j[k], chain(k)
        if k in headings or k in on_page:
            continue
        if k in NOT_WORK:
            left.append(k)
            continue
        root = next((ROOTS[x] for x in up if x in ROOTS), "")
        stream = ("Technical Design" if k.startswith("SDI-") else BY_KEY.get(k) or root
                  or TEAM.get((r.get("assignee") or "").lower()) or OTHER)
        area = next((clean(j[x]["title"]) for x in up[1:] if x in j and x not in ROOTS), "")
        if stream == "New server" and up[1:] and up[1] in j:
            area = clean(j[up[1]]["title"]).replace("Server build · ", "")
        items.append(dict(id=k, jira=k, group=stream, stream=stream, area=area, title=clean(r["title"]),
                          status=STATUS.get(r["status"], r["status"]), owner=(r.get("assignee") or "").title(),
                          jira_updated=r.get("updated", ""), sdi_only=True, kind="Jira item"))
    return items, sorted(headings, key=num), left


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--jira", required=True)
    ap.add_argument("--names", required=True)
    ap.add_argument("--read", required=True, help="when Jira was read: YYYY-MM-DD HH:MM")
    ap.add_argument("--tracker", default=str(HERE / "tracker_items.json"))
    ap.add_argument("--out", default=str(HERE / "software_items.json"))
    a = ap.parse_args()
    if not Path(a.names).exists():
        raise SystemExit("STOP: the private names file is needed, so no customer or staff name in a title reaches git")
    rows = json.loads(Path(a.jira).read_text(encoding="utf-8"))
    rows = list(rows.values()) if isinstance(rows, dict) else rows
    tracker = json.loads(Path(a.tracker).read_text(encoding="utf-8"))["items"]
    items, headings, left = build(rows, tracker, json.loads(Path(a.names).read_text(encoding="utf-8")))
    doc = {"jira_read": a.read, "jira_url": JIRA_URL, "streams": ORDER, "headings": headings, "left_out": left,
           "items": items}
    Path(a.out).write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    for s in ORDER:
        g = [i for i in items if i["stream"] == s]
        d = sum(i["status"] == "Done" for i in g)
        p = sum(i["status"] == "In Progress" for i in g)
        print(f"{s:18} {len(g):4}  done {d:3}  in progress {p:3}  not started {sum(i['status'] == 'To Do' for i in g):3}"
              f"  last change {max((i['jira_updated'] for i in g), default='-')}")
    print(f"{len(items)} tickets, {len(headings)} headings, {len(left)} left out ({', '.join(left)}) -> {a.out}")


if __name__ == "__main__":
    main()
