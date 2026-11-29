"""
The screens a workspace can switch on.

Built-in modules are the screens Monday2Friday ships. Any other function joins
a workspace's menu without code, as a drop-in:

  {"id": "estimating", "kind": "link",  "title": "SDI Estimating", "url": "/estimating"}
  {"id": "finance",    "kind": "embed", "title": "Finance queue",  "url": "/finance/queue"}

"link" opens the page in a new tab; "embed" shows it inside Monday2Friday.
Drop-in URLs must be on this site (start with "/") or https.
"""
from __future__ import annotations

BUILT_IN = {
    "dashboard": {"title": "Director dashboard", "group": "Commercial", "needs": ["forecast"]},
    "review": {"title": "Weekly review", "group": "Commercial", "needs": ["forecast"]},
    "variations": {"title": "Variations", "group": "Commercial", "needs": ["projects"]},
    "accounts": {"title": "Accounts", "group": "Commercial", "needs": ["projects"]},
    "am": {"title": "AM workspace", "group": "Workspaces", "needs": ["projects"]},
    "pm": {"title": "PM overview", "group": "Workspaces", "needs": ["projects"]},
    "projects": {"title": "All projects", "group": "Workspaces", "needs": ["projects"]},
    "questions": {"title": "Open questions", "group": "Pilot", "needs": []},
    "settings": {"title": "Settings and data", "group": "Pilot", "needs": []},
    "roadmap": {"title": "Coming next", "group": "Pilot", "needs": []},
}
DROP_IN_KINDS = {"link", "embed"}


def resolve_modules(spec: list) -> list[dict]:
    """The workspace's modules, in its order, as dicts the page can draw a menu from."""
    out, seen = [], set()
    for item in spec or list(BUILT_IN):
        if isinstance(item, str):
            if item not in BUILT_IN:
                raise ValueError(f"unknown module '{item}'; built-in modules are {', '.join(BUILT_IN)}")
            mod = {"id": item, "kind": "builtin", **BUILT_IN[item]}
        elif isinstance(item, dict):
            kind = item.get("kind")
            if kind not in DROP_IN_KINDS:
                raise ValueError(f"module '{item.get('id')}' needs kind 'link' or 'embed'")
            url = str(item.get("url") or "")
            if not (url.startswith("/") and not url.startswith("//")) and not url.startswith("https://"):
                raise ValueError(f"module '{item.get('id')}' url must start with '/' or 'https://'")
            if not item.get("id") or not item.get("title"):
                raise ValueError("a drop-in module needs an 'id' and a 'title'")
            mod = {"id": item["id"], "kind": kind, "title": item["title"], "url": url,
                   "group": item.get("group", "More"), "needs": []}
        else:
            raise ValueError("a module is a built-in name or a drop-in object")
        if mod["id"] in seen:
            raise ValueError(f"module '{mod['id']}' is listed twice")
        seen.add(mod["id"])
        out.append(mod)
    return out
