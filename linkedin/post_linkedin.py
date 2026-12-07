#!/usr/bin/env python3
"""Posts GITA For YOUth's scheduled posters to LinkedIn (a personal profile and/or a Company Page).

Runs from GitHub Actions every 30 minutes (.github/workflows/linkedin.yml). Each run posts every item in
linkedin/queue.json whose time has come (in the last LOOKBACK_HOURS) and that is not yet in linkedin/posted.json,
to every target whose secrets are set:
  LI_PERSON_TOKEN                 -> your own profile (scopes: openid profile w_member_social)
  LI_ORG_TOKEN + LI_ORG_ID        -> the Company Page (scope: w_organization_social; you must be a Page admin)
Images come from this repository (posters/, carousel/, year2027/). Uses only the Python standard library.
"""
import json, os, re, sys, time, urllib.request, urllib.error
from datetime import datetime, timezone, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QUEUE = os.path.join(ROOT, "linkedin", "queue.json")
POSTED = os.path.join(ROOT, "linkedin", "posted.json")
VERSION = os.environ.get("LI_VERSION") or "202610"
LOOKBACK_HOURS = float(os.environ.get("LOOKBACK_HOURS") or 6)
DRY = os.environ.get("DRY_RUN", "").lower() in ("1", "true", "yes")
ONLY = os.environ.get("ONLY_ID", "").strip()

class LIError(Exception):
    def __init__(self, status, body): super().__init__(f"HTTP {status}: {body[:400]}"); self.status = status

def call(method, url, token, body=None, raw=None, ctype="application/json", rest=True):
    headers = {"Authorization": f"Bearer {token}"}
    if rest: headers.update({"LinkedIn-Version": VERSION, "X-Restli-Protocol-Version": "2.0.0"})
    data = None
    if body is not None: data = json.dumps(body).encode(); headers["Content-Type"] = "application/json"
    if raw is not None: data = raw; headers["Content-Type"] = ctype
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            txt = r.read().decode("utf-8", "replace")
            return r.status, dict(r.headers), (json.loads(txt) if txt.strip().startswith("{") else txt)
    except urllib.error.HTTPError as e:
        raise LIError(e.code, e.read().decode("utf-8", "replace"))

# LinkedIn "little text": these characters must be escaped; #words become real hashtags.
RESERVED = re.compile(r"([\\|{}@\[\]()<>#*_~])")
def little_text(s):
    out = []
    for tok in re.split(r"(#[A-Za-z][A-Za-z0-9_]*)", s):
        if re.fullmatch(r"#[A-Za-z][A-Za-z0-9_]*", tok): out.append("{hashtag|\\#|" + tok[1:] + "}")
        else: out.append(RESERVED.sub(r"\\\1", tok))
    return "".join(out)

def person_urn(token):
    _, _, me = call("GET", "https://api.linkedin.com/v2/userinfo", token, rest=False)
    return f"urn:li:person:{me['sub']}", me.get("name", "")

def upload_image(token, owner, path):
    _, _, init = call("POST", "https://api.linkedin.com/rest/images?action=initializeUpload", token,
                      body={"initializeUploadRequest": {"owner": owner}})
    v = init["value"]
    with open(os.path.join(ROOT, path), "rb") as f: data = f.read()
    call("PUT", v["uploadUrl"], token, raw=data, ctype="application/octet-stream", rest=False)
    return v["image"]

def publish(token, owner, item):
    imgs = [upload_image(token, owner, p) for p in item["images"]]
    time.sleep(3)  # let LinkedIn finish processing the images
    content = {"media": {"id": imgs[0]}} if len(imgs) == 1 else {"multiImage": {"images": [{"id": i} for i in imgs]}}
    body = {"author": owner, "commentary": little_text(item["text"]), "visibility": "PUBLIC",
            "distribution": {"feedDistribution": "MAIN_FEED", "targetEntities": [], "thirdPartyDistributionChannels": []},
            "content": content, "lifecycleState": "PUBLISHED", "isReshareDisabledByAuthor": False}
    _, h, _ = call("POST", "https://api.linkedin.com/rest/posts", token, body=body)
    return h.get("x-restli-id") or h.get("X-RestLi-Id") or ""

def main():
    targets = []
    if os.environ.get("LI_PERSON_TOKEN"):
        tok = os.environ["LI_PERSON_TOKEN"].strip()
        urn, name = person_urn(tok)
        targets.append(("person", tok, urn)); print(f"Profile: {name} ({urn})")
    if os.environ.get("LI_ORG_TOKEN") and os.environ.get("LI_ORG_ID"):
        targets.append(("org", os.environ["LI_ORG_TOKEN"].strip(), f"urn:li:organization:{os.environ['LI_ORG_ID'].strip()}"))
        print(f"Company Page: urn:li:organization:{os.environ['LI_ORG_ID'].strip()}")
    if not targets: print("No LinkedIn secrets set (LI_PERSON_TOKEN, or LI_ORG_TOKEN + LI_ORG_ID). Nothing to do."); return 0
    queue = json.load(open(QUEUE, encoding="utf-8"))
    posted = json.load(open(POSTED, encoding="utf-8")) if os.path.exists(POSTED) else {}
    now = datetime.now(timezone.utc)
    if ONLY: due = [q for q in queue if q["id"] == ONLY]
    else: due = [q for q in queue if now - timedelta(hours=LOOKBACK_HOURS) <= datetime.fromisoformat(q["at"]) <= now]
    if DRY:
        nxt = next((q for q in queue if datetime.fromisoformat(q["at"]) > now), None)
        print(f"DRY RUN OK. Due now: {[q['id'] for q in due]}. Next: {nxt and nxt['id']} at {nxt and nxt['at']}")
        return 0
    failed = 0
    for item in due:
        for kind, tok, urn in targets:
            key = f"{item['id']}|{kind}"
            if key in posted: continue
            try:
                pid = publish(tok, urn, item)
                posted[key] = {"post": pid, "at": now.isoformat()}
                print(f"Posted {item['id']} to {kind}: {pid}")
            except LIError as e:
                failed += 1
                print(f"FAILED {item['id']} to {kind}: {e}", file=sys.stderr)
                if e.status == 401: print(f"::error::The LinkedIn token for the {kind} has expired or was revoked. Generate a new one and update the secret.")
            json.dump(posted, open(POSTED, "w", encoding="utf-8"), indent=1)
    if not due: print("Nothing due.")
    return 1 if failed else 0

if __name__ == "__main__":
    sys.exit(main())
