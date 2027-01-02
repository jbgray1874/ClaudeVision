"""Made-up rows only. Barred sales orders (status B) leave the load whole, and never take a live line with them."""
import run_transactions as rt

N = dict(rt.GRIDS)["SOH"]


def row(order, status):
    r = [""] * (N + 3)
    r[N], r[N + 2] = order, status
    return r


def ok(what, good):
    print(("PASS  " if good else "FAIL  ") + what)
    return good


def stops(rows, status):
    try:
        rt.orders_with_status(rows, status)
    except SystemExit as e:
        return str(e)
    return ""


rows = [row("001", "B"), row("001", "B "), row("002", ""), row("003", "H"), row("004", "B"), row("005", " ")]
good = [ok("only the barred orders, each once", rt.orders_with_status(rows, "B") == ["001", "004"]),
        ok("another status is its own list", rt.orders_with_status(rows, "H") == ["003"]),
        ok("an order with a live line as well stops the build", "002" in stops(rows + [row("002", "B")], "B")),
        ok("a status nobody has stops the build", "no sales order" in stops(rows, "X"))]
print("ALL PASS" if all(good) else f"{good.count(False)} FAILED")
raise SystemExit(0 if all(good) else 1)
