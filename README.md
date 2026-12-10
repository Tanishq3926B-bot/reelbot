# reelbot (zero budget)
Gemini (script) -> edge-tts (voice) -> Pexels (footage) -> FFmpeg (edit + captions) -> YouTube Shorts + Instagram Reels, scheduled by GitHub Actions.

## Setup
1. Create a PUBLIC GitHub repo and push this folder to it (public = free unlimited Actions minutes).
2. Free API keys:
   - Gemini: https://aistudio.google.com/apikey  -> secret GEMINI_API_KEY
   - Pexels: https://www.pexels.com/api/        -> secret PEXELS_API_KEY
3. YouTube: Google Cloud Console -> new project -> enable "YouTube Data API v3" -> OAuth consent screen
   (External, then click PUBLISH APP so it is "In production", otherwise the token dies in 7 days)
   -> Credentials -> OAuth client ID -> Desktop app -> download as client_secret.json.
   Run `python auth_youtube_once.py` locally, sign in, copy the 3 values into secrets
   YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN.
   Then submit Google's "YouTube API Services - Audit and Quota Extension" form, otherwise API uploads stay private.
4. Instagram: account must be Business/Creator, linked to a Facebook Page. At developers.facebook.com create an app,
   add Instagram Graph API, generate a long-lived PAGE access token (these don't expire) with permissions
   instagram_basic, instagram_content_publish, pages_show_list, pages_read_engagement.
   Secrets: IG_USER_ID (Instagram business account id), IG_TOKEN.
5. Repo Settings -> Variables -> add NICHE (e.g. "creepy history facts"). Settings -> Actions -> General ->
   Workflow permissions -> Read and write.
6. Actions tab -> "make-and-post-reel" -> Run workflow to test. After that it runs daily.
