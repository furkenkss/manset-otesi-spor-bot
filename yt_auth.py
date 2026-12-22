"""
One-time helper to get YT_REFRESH_TOKEN for GitHub Actions Secrets.
Run on your own computer once:
    pip install google-auth-oauthlib google-api-python-client
    python3 yt_auth.py
Never commit client_secret.json or your refresh token to GitHub!
"""

import json
import os
from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.readonly"]


def main() -> None:
    if not os.path.exists("client_secret.json"):
        print("Önce Google Cloud Console'dan indirdiğin 'client_secret.json' dosyasını bu klasöre koy.")
        return

    with open("client_secret.json", "r", encoding="utf-8") as fh:
        cfg = json.load(fh)
    installed = cfg.get("installed") or cfg.get("web") or {}

    flow = InstalledAppFlow.from_client_secrets_file("client_secret.json", SCOPES)
    creds = flow.run_local_server(port=0, access_type="offline", prompt="consent")

    from googleapiclient.discovery import build
    items = build("youtube", "v3", credentials=creds, cache_discovery=False).channels().list(
        part="snippet", mine=True).execute().get("items") or []
    for it in items:
        print(f"\nSeçilen kanal: {it['snippet'].get('title')} ({it['snippet'].get('customUrl', '')})")
    print("Kanal yanlışsa bu değerleri KULLANMA; betiği yeniden çalıştırıp doğru kanalı seç.")

    print("\n--- GitHub Secrets içine eklenecek değerler ---")
    print("YT_CLIENT_ID     =", installed.get("client_id", ""))
    print("YT_CLIENT_SECRET =", installed.get("client_secret", ""))
    print("YT_REFRESH_TOKEN =", creds.refresh_token or "")
    print("-----------------------------------------------")
    print("Bu değerleri GitHub → Settings → Secrets and variables → Actions altına ekle ve client_secret.json dosyasını sil.")


if __name__ == "__main__":
    main()