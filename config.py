import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# -------------------- MongoDB --------------------
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/whatsapp_bot")
DB_NAME = os.getenv("DB_NAME", "R1_rides")

# -------------------- Security --------------------
SECRET_KEY = os.getenv("SECRET_KEY", "fallback-super-secret")
JWT_ALGORITHM = "HS256"
JWT_EXP_HOURS = int(os.getenv("JWT_EXP_HOURS", 12))
TEST_MODE = os.getenv("TEST_MODE", "True").lower() in ("true", "1")

# -------------------- Base URL --------------------
BASE_URL = os.getenv("BASE_URL")

# -------------------- Stripe --------------------
STRIPE_SECRET_KEY = os.getenv("STRIPE_SECRET_KEY")
STRIPE_WEBHOOK_SECRET = os.getenv("STRIPE_WEBHOOK_SECRET")

# -------------------- Twilio --------------------
TWILIO_SID = os.getenv("TWILIO_ACCOUNT_SID")
TWILIO_TOKEN = os.getenv("TWILIO_AUTH_TOKEN")
TWILIO_WHATSAPP_FROM = os.getenv("TWILIO_WHATSAPP_FROM", "+14155238886")

# -------------------- Google Maps --------------------
GOOGLE_MAPS_API_KEY = os.getenv("GOOGLE_MAPS_API_KEY")

# -------------------- Admin --------------------
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD_HASH = os.getenv("ADMIN_PASSWORD_HASH")

# -------------------- Validation --------------------
missing = []
for key, value in {
    "TWILIO_ACCOUNT_SID": TWILIO_SID,
    "TWILIO_AUTH_TOKEN": TWILIO_TOKEN,
    "STRIPE_SECRET_KEY": STRIPE_SECRET_KEY,
    "STRIPE_WEBHOOK_SECRET": STRIPE_WEBHOOK_SECRET,
    "GOOGLE_MAPS_API_KEY": GOOGLE_MAPS_API_KEY,
}.items():
    if not value:
        missing.append(key)

if missing:
    raise Exception(f"Missing environment variables: {', '.join(missing)}")
