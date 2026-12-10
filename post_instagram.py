import os, json, time, requests

meta = json.load(open("output/meta.json"))
uid, token, url = os.environ["IG_USER_ID"], os.environ["IG_TOKEN"], os.environ["VIDEO_URL"]
G = "https://graph.facebook.com/v21.0"

r = requests.post(f"{G}/{uid}/media", data={
    "media_type": "REELS", "video_url": url, "caption": meta["caption"],
    "share_to_feed": "true", "access_token": token})
r.raise_for_status()
cid = r.json()["id"]

for _ in range(40):  # wait up to ~6 min for Instagram to process
    s = requests.get(f"{G}/{cid}", params={"fields": "status_code,status", "access_token": token}).json()
    print("IG status:", s)
    if s.get("status_code") == "FINISHED":
        break
    if s.get("status_code") == "ERROR":
        raise SystemExit(f"Instagram processing failed: {s}")
    time.sleep(10)

p = requests.post(f"{G}/{uid}/media_publish", data={"creation_id": cid, "access_token": token})
p.raise_for_status()
print("Instagram published:", p.json())
