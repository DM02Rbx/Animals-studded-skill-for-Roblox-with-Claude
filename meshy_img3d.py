# Meshy image -> 3D (one image or 1 to 4 views), direct API.
# API key: environment variable MESHY_API_KEY, or the file ~/.meshy/api_key.txt (never inside the project).
# Usage:
#   python meshy_img3d.py balance
#   python meshy_img3d.py launch <config.json> <output_dir>   -> starts the tasks not started yet
#   python meshy_img3d.py follow <config.json> <output_dir>   -> waits and downloads (glb, low poly, textures, previews)
# config: { "items": [ { "key": "A", "images": ["path.png", ...], "body": { ...Meshy parameters... } } ] }
#   1 image -> /openapi/v1/image-to-3d ; 2 to 4 -> /openapi/v1/multi-image-to-3d (the 1st one = front view)
# Image paths are relative to the config file.
import base64, json, os, sys, time, urllib.request, urllib.error

KEY = os.environ.get("MESHY_API_KEY") or open(os.path.join(os.path.expanduser("~"), ".meshy", "api_key.txt"),
                                              encoding="utf-8").read().strip()
BASE = "https://api.meshy.ai"


def call(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method,
                                 headers={"Authorization": "Bearer " + KEY, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code} {e.read().decode()[:500]}")


def data_uri(p):
    ext = os.path.splitext(p)[1].lower().strip(".")
    mime = {"jpg": "jpeg", "jpeg": "jpeg", "png": "png", "webp": "webp"}[ext]
    return f"data:image/{mime};base64," + base64.b64encode(open(p, "rb").read()).decode()


def get(url, path):
    with urllib.request.urlopen(url, timeout=300) as r, open(path, "wb") as f:
        f.write(r.read())


cmd = sys.argv[1]
if cmd == "balance":
    print(call("GET", "/openapi/v1/balance"))
    sys.exit()

cfg_path, out = sys.argv[2], sys.argv[3]
cfg = json.load(open(cfg_path, encoding="utf-8"))
base_dir = os.path.dirname(os.path.abspath(cfg_path))
os.makedirs(out, exist_ok=True)
sp = os.path.join(out, "meshy_state.json")
state = json.load(open(sp, encoding="utf-8")) if os.path.exists(sp) else {}


def save():
    json.dump(state, open(sp, "w", encoding="utf-8"), indent=1, ensure_ascii=False)


def route(it):
    return "multi-image-to-3d" if len(it["images"]) > 1 else "image-to-3d"


if cmd == "launch":
    for it in cfg["items"]:
        if state.get(it["key"], {}).get("id"):
            continue
        imgs = [data_uri(os.path.join(base_dir, p)) for p in it["images"]]
        body = dict(it.get("body", {}))
        if len(imgs) > 1:
            body["image_urls"] = imgs
        else:
            body["image_url"] = imgs[0]
        for k in ("texture_image_urls",):
            if k in body:
                body[k] = [data_uri(os.path.join(base_dir, p)) for p in body[k]]
        r = call("POST", "/openapi/v1/" + route(it), body)
        state[it["key"]] = {"id": r["result"], "route": route(it)}
        save()
        print("LAUNCHED", it["key"], route(it), r["result"])

elif cmd == "follow":
    t0 = time.time()
    while time.time() - t0 < 3000:
        pending = False
        for key, s in state.items():
            if s.get("done") or s.get("failed"):
                continue
            r = call("GET", f"/openapi/v1/{s['route']}/{s['id']}")
            st = r.get("status")
            if st == "SUCCEEDED":
                d = os.path.join(out, key)
                os.makedirs(d, exist_ok=True)
                json.dump(r, open(os.path.join(d, "task.json"), "w"), indent=1)
                for f, u in (r.get("model_urls") or {}).items():
                    if u and f in ("glb", "pre_remeshed_glb"):
                        get(u, os.path.join(d, f"{key}_{f}.glb"))
                lp = r.get("low_poly") or {}
                for f, u in (lp.get("model_urls") or {}).items():
                    if u and f == "glb":
                        get(u, os.path.join(d, f"{key}_lowpoly.glb"))
                for t in r.get("texture_urls") or []:
                    for k, u in t.items():
                        if u:
                            get(u, os.path.join(d, f"{key}_{k}.png"))
                tu = r.get("thumbnail_urls") or {}
                if not tu and r.get("thumbnail_url"):
                    tu = {"front": r["thumbnail_url"]}
                for k, u in tu.items():
                    if u:
                        get(u, os.path.join(d, f"{key}_preview_{k}.png"))
                s["done"] = True
                s["credits"] = r.get("consumed_credits")
                save()
                print("OK", key, "credits", r.get("consumed_credits"), sorted(os.listdir(d)))
            elif st in ("FAILED", "CANCELED", "EXPIRED"):
                s["failed"] = str(r.get("task_error"))
                save()
                print("FAILED", key, r.get("task_error"))
            else:
                pending = True
                print(key, st, r.get("progress"))
        if not pending:
            break
        time.sleep(20)
    print("END", {k: ("ok" if v.get("done") else v.get("failed") or "running") for k, v in state.items()})
