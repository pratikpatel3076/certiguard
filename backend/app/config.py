"""Central configuration.

Every setting can be overridden with an environment variable, so nothing
machine-specific has to be edited in the code.
"""
import os
import shutil
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent        # backend/app
BACKEND_DIR = APP_DIR.parent                      # backend
PROJECT_DIR = BACKEND_DIR.parent                  # repository root
ARTIFACTS_DIR = APP_DIR / "artifacts"             # committed build outputs
DATA_DIR = BACKEND_DIR / "data"                   # machine-local, git-ignored


def _load_env_file(path):
    """Read KEY=value lines from a .env file into the environment (values
    already set in the real environment win). Secrets live only there."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_env_file(PROJECT_DIR / ".env")


def _default_tesseract():
    standard = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
    if standard.exists():
        return str(standard)
    return shutil.which("tesseract") or "tesseract"


# --- OCR ---
TESSERACT_CMD = os.getenv("CERTIGUARD_TESSERACT_CMD") or _default_tesseract()
PDF_RENDER_DPI = 300
MIN_READABLE_WORDS = 3   # fewer words than this -> "no readable text"

# --- ML ---
MODEL_PATH = Path(os.getenv(
    "CERTIGUARD_MODEL_PATH",
    ARTIFACTS_DIR / "certificate_classifier.joblib",
))
MODEL_METRICS_PATH = ARTIFACTS_DIR / "model_metrics.json"
TRAINING_DATA_PATH = ARTIFACTS_DIR / "training_data.csv"

# --- Blockchain ---
GANACHE_URL = os.getenv("CERTIGUARD_GANACHE_URL", "http://127.0.0.1:7545")
CONTRACT_SOURCE_PATH = PROJECT_DIR / "contracts" / "CertificateRegistry.sol"
CONTRACT_ARTIFACT_PATH = ARTIFACTS_DIR / "CertificateRegistry.json"   # ABI + bytecode
CONTRACT_DEPLOYMENT_PATH = DATA_DIR / "contract_deployment.json"       # address on *this* chain
# Optional override; normally the address is read from the deployment file.
CONTRACT_ADDRESS = os.getenv("CERTIGUARD_CONTRACT_ADDRESS")
SOLC_VERSION = "0.8.24"
EVM_VERSION = "paris"   # Ganache 7.7 predates Shanghai (no PUSH0 opcode)

# --- Issuance ---
# The issuing institution printed on certificates (fictional by default).
INSTITUTION_NAME = os.getenv("CERTIGUARD_INSTITUTION_NAME", "Northbridge Institute of Technology")
# Base address printed in each certificate's QR code. Set it to an address a
# phone can reach (e.g. http://192.168.1.20:5173) for scanning with a camera.
PUBLIC_URL = os.getenv("CERTIGUARD_PUBLIC_URL", "http://localhost:5173").rstrip("/")
MAX_BATCH_SIZE = 200

# --- Database ---
DATABASE_URL = os.getenv(
    "CERTIGUARD_DATABASE_URL",
    f"sqlite:///{(DATA_DIR / 'certiguard.db').as_posix()}",
)

# --- Accounts and security (R4) ---
# The token-signing secret comes only from .env (see .env.example). Without
# one, a random secret is made at start-up: logins then last until a restart.
JWT_SECRET = os.getenv("CERTIGUARD_JWT_SECRET") or ""
JWT_SECRET_FROM_ENV = bool(JWT_SECRET)
if not JWT_SECRET:
    import secrets as _secrets
    JWT_SECRET = _secrets.token_urlsafe(48)
JWT_HOURS = float(os.getenv("CERTIGUARD_JWT_HOURS", "8"))
# Password for the fictional demo accounts that seed_demo creates.
DEMO_PASSWORD = os.getenv("CERTIGUARD_DEMO_PASSWORD") or ""

# Requests allowed per client per minute on the main endpoints (429 beyond).
RATE_LIMITS = {
    "login": int(os.getenv("CERTIGUARD_RATE_LOGIN", "5")),
    "verify": int(os.getenv("CERTIGUARD_RATE_VERIFY", "30")),
    "bulk": int(os.getenv("CERTIGUARD_RATE_BULK", "10")),
    "public": int(os.getenv("CERTIGUARD_RATE_PUBLIC", "60")),
    "write": int(os.getenv("CERTIGUARD_RATE_WRITE", "30")),
}
MAX_BULK_ROWS = 500
