"""Keep script output short: every line a script prints goes into the agent's context and costs tokens.

Scripts print counts and the first few items per group, and write the full list to a file when it was cut.
  --limit N   items printed per group (default 10, or the EDA_OUT_LIMIT environment variable; 0 = all)
  --full      print everything (same as --limit 0)
Full lists that were cut go to .eda_out/<script>.json in the working folder unless the script has its own --save.
"""
import json
import os
import sys

DEFAULT_LIMIT = int(os.environ.get("EDA_OUT_LIMIT", "10"))
OUT_DIR = ".eda_out"


def add_args(ap, limit=None):
    ap.add_argument("--limit", type=int, default=DEFAULT_LIMIT if limit is None else limit,
                    help="items printed per group (0 = all)")
    ap.add_argument("--full", action="store_true", help="print everything (same as --limit 0)")


def limit_of(a):
    return 0 if getattr(a, "full", False) else max(0, getattr(a, "limit", DEFAULT_LIMIT))


def print_items(items, limit, prefix="    - "):
    """Print up to limit items; return True if some were left out."""
    shown = items if not limit else items[:limit]
    for i in shown:
        print(f"{prefix}{i}")
    if limit and len(items) > limit:
        print(f"{' ' * (len(prefix) - 2)}... and {len(items) - limit} more")
        return True
    return False


def save_full(obj, name, path=None):
    """Write obj as JSON to path (or .eda_out/<name>.json) and return the path."""
    path = path or os.path.join(OUT_DIR, f"{name}.json")
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    return path


def note_saved(path):
    print(f"(full list: {path}. Read only the part you need, e.g. with grep.)", file=sys.stdout)


def count_by(items, key):
    """[(value, count)] sorted by count, most first."""
    c = {}
    for i in items:
        k = key(i)
        c[k] = c.get(k, 0) + 1
    return sorted(c.items(), key=lambda kv: (-kv[1], str(kv[0])))


def save_image(data, path, max_px=1280):
    """Write PNG bytes to path. If Pillow is installed and the long side is over max_px (0 = keep), shrink it:
    an image costs tokens by its pixel count (roughly width × height / 750), so a smaller one is cheaper to look at.
    Return a short description for the script to print."""
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    try:
        from PIL import Image
    except ImportError:
        return f"{path} (Pillow not installed: size not reduced)"
    with Image.open(path) as im:
        w, h = im.size
        if max_px and max(w, h) > max_px:
            k = max_px / max(w, h)
            im.resize((max(1, round(w * k)), max(1, round(h * k))), Image.LANCZOS).save(path)
            return f"{path} ({w}x{h} → {round(w * k)}x{round(h * k)} px)"
    return f"{path} ({w}x{h} px)"
