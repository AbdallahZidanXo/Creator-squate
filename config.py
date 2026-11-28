import os
from dotenv import load_dotenv
load_dotenv()
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SECRET_KEY = os.getenv("SECRET_KEY", "dev-change-me")
DB_PATH = os.getenv("DB_PATH", os.path.join(BASE_DIR, "creator_square.db"))
BASE_URL = os.getenv("BASE_URL", "http://localhost:5000").rstrip("/")
ALLOW_DEMO = os.getenv("ALLOW_DEMO", "1") == "1"
FB_VIEWS_METRIC = os.getenv("FB_VIEWS_METRIC", "page_media_view")
FB_V = "v19.0"
YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY", "").strip()
REQUIRE_VERIFY = os.getenv("REQUIRE_VERIFY", "1") == "1"
# Default account: log in without email verification. Set ENABLE_DEFAULT_USER=0 before going public.
ENABLE_DEFAULT_USER = os.getenv("ENABLE_DEFAULT_USER", "1") == "1"
DEFAULT_USER = os.getenv("DEFAULT_USER", "admin").strip().lower()
DEFAULT_PASSWORD = os.getenv("DEFAULT_PASSWORD", "admin123")
SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "465") or 465)
SMTP_USER = os.getenv("SMTP_USER", "").strip()
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "").replace(" ", "")
MAIL_FROM = os.getenv("MAIL_FROM", "").strip()
FB_SCOPES = ["pages_show_list", "pages_read_engagement", "read_insights",
             "instagram_basic", "instagram_manage_insights"]

# كل منصة هنا. لإضافة API: حط المفاتيح في .env بس، من غير ما تغيّر الكود.
PLATFORMS = {
    "youtube": {"name": "YouTube", "color": "#FF0000", "id_env": "YOUTUBE_CLIENT_ID", "secret_env": "YOUTUBE_CLIENT_SECRET",
                "id_param": "client_id", "auth_url": "https://accounts.google.com/o/oauth2/v2/auth",
                "token_url": "https://oauth2.googleapis.com/token",
                "scopes": ["https://www.googleapis.com/auth/youtube.readonly",
                           "https://www.googleapis.com/auth/yt-analytics.readonly"],
                "extra": {"access_type": "offline", "prompt": "consent"}},
    "facebook": {"name": "Facebook", "color": "#1877F2", "id_env": "FACEBOOK_APP_ID", "secret_env": "FACEBOOK_APP_SECRET",
                 "id_param": "client_id", "auth_url": f"https://www.facebook.com/{FB_V}/dialog/oauth",
                 "token_url": f"https://graph.facebook.com/{FB_V}/oauth/access_token", "scopes": FB_SCOPES, "extra": {}},
    "instagram": {"name": "Instagram", "color": "#A855F7", "id_env": "FACEBOOK_APP_ID", "secret_env": "FACEBOOK_APP_SECRET",
                  "id_param": "client_id", "auth_url": f"https://www.facebook.com/{FB_V}/dialog/oauth",
                  "token_url": f"https://graph.facebook.com/{FB_V}/oauth/access_token", "scopes": FB_SCOPES, "extra": {}},
    "tiktok": {"name": "TikTok", "color": "#00F2EA", "id_env": "TIKTOK_CLIENT_KEY", "secret_env": "TIKTOK_CLIENT_SECRET",
               "id_param": "client_key", "auth_url": "https://www.tiktok.com/v2/auth/authorize/",
               "token_url": "https://open.tiktokapis.com/v2/oauth/token/",
               "scopes": ["user.info.basic", "user.info.stats", "video.list"], "extra": {}},
}

def creds(p):
    c = PLATFORMS[p]
    return os.getenv(c["id_env"], "").strip(), os.getenv(c["secret_env"], "").strip()

def is_live(p):
    a, b = creds(p)
    return bool(a and b)

DEV_LINKS = {"youtube": "https://console.cloud.google.com/apis/credentials", "facebook": "https://developers.facebook.com/apps",
             "instagram": "https://developers.facebook.com/apps", "tiktok": "https://developers.tiktok.com/apps"}

def setup_info():
    """What the Connect page shows so you only have to paste the keys into .env."""
    return [{"key": k, "name": c["name"], "live": is_live(k), "id_env": c["id_env"], "secret_env": c["secret_env"],
             "redirect": f"{BASE_URL}/callback/{k}", "scopes": c["scopes"], "dev": DEV_LINKS[k]} for k, c in PLATFORMS.items()]
