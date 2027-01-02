"""Which of the Sage X3 pages' addresses several processes may answer at once on the new server (2 Jan 2027).

One process of Python uses one processor at a time, and the new server has 16. So the pages run as:
  * the main process (port 8071): every change, every background job, and anything that remembers something in memory
  * the readers (ports 8072 to 8077, one process each): only the GETs below. Each is answered from files, so any of them
    gives the same answer, and none of them writes anything.
The front door (Caddy) sends a GET for one of READS to the readers and everything else to the main process. A reader refuses
anything else itself (x3_pages_app.py), so a mistake in the front door can't lead to two processes writing.

    python x3_pages_split.py          prints the addresses, as Caddy wants them
"""
PREFIXES = ("/api/live-orders", "/api/estimate-x3", "/api/daily-sales", "/api/tracker", "/api/commercial-invoice")

# A * at the end: anything below it. Not here on purpose: Regenerate and its status, the invoice screen, Reconciliation,
# pro forma reads, the two screens with their own passcode (the count of wrong tries is kept in memory), and opening one
# part (a part the morning's copy hasn't got is read from Sage X3 and added to the copy).
READS = ("/api/live-orders/latest", "/api/live-orders/history", "/api/live-orders/files", "/api/live-orders/run/*",
         "/api/live-orders/workbook/*", "/api/live-orders/file/*", "/api/live-orders/preview/*",
         "/api/live-orders/capacity", "/api/live-orders/notes", "/api/live-orders/watch", "/api/live-orders/x3/live",
         "/api/live-orders/prototypes", "/api/live-orders/search/data",
         "/api/estimate-x3/runs", "/api/estimate-x3/run/*", "/api/estimate-x3/saved", "/api/estimate-x3/saved/*",
         "/api/tracker/items", "/api/tracker/changes", "/api/tracker/export")
NOT_READS = ("what", "partso")     # /search/data?what=partso can start a fresh read from Access: the main process only


def can_read(method, path, query=None):
    return (method in ("GET", "HEAD") and (query or {}).get(NOT_READS[0]) != NOT_READS[1]
            and any(path.startswith(r[:-1]) if r.endswith("*") else path == r for r in READS))


if __name__ == "__main__":
    print(" ".join(READS))
