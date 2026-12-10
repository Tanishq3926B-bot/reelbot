import os, json
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

meta = json.load(open("output/meta.json"))
creds = Credentials(
    None,
    refresh_token=os.environ["YT_REFRESH_TOKEN"],
    token_uri="https://oauth2.googleapis.com/token",
    client_id=os.environ["YT_CLIENT_ID"],
    client_secret=os.environ["YT_CLIENT_SECRET"],
    scopes=["https://www.googleapis.com/auth/youtube.upload"],
)
yt = build("youtube", "v3", credentials=creds)
body = {
    "snippet": {
        "title": f'{meta["title"]} #Shorts'[:100],
        "description": meta["caption"] + "\n\n#Shorts",
        "tags": meta["tags"],
        "categoryId": "27",
    },
    "status": {
        "privacyStatus": "public",
        "selfDeclaredMadeForKids": False,
        "containsSyntheticMedia": True,  # AI disclosure
    },
}
req = yt.videos().insert(part="snippet,status", body=body,
                         media_body=MediaFileUpload("output/reel.mp4", mimetype="video/mp4", resumable=True))
resp = None
while resp is None:
    _, resp = req.next_chunk()
print("YouTube uploaded:", resp["id"])
