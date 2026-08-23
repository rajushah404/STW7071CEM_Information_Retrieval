"""Central configuration for the Coventry University vertical search engine.

Edit CONTACT_EMAIL before running the crawler — a real contact address in the
User-Agent is part of being a polite crawler.
"""
from pathlib import Path

# --- Target -----------------------------------------------------------------
BASE_URL = "https://pureportal.coventry.ac.uk"
ORG_SLUG = "centre-for-healthcare-and-community-transformation"
ORG_URL = f"{BASE_URL}/en/organisations/{ORG_SLUG}"
# These two bulk-listing endpoints are the "obvious" way to crawl the centre and
# are what a first version of this crawler used — but PurePortal now serves a
# Cloudflare Turnstile challenge (403, header `Cf-Mitigated: challenge`) on both
# of them, confirmed independently of this codebase and unaffected by retries or
# cookies. ORG_URL itself, and every individual person/publication page, are NOT
# behind that challenge, which is why src/crawler.py no longer walks these two
# URLs directly — see its module docstring for the discovery strategy used instead.
PERSONS_URL = f"{ORG_URL}/persons/"
PUBLICATIONS_URL = f"{ORG_URL}/publications/"

# --- Crawl politeness -------------------------------------------------------
CONTACT_EMAIL = "raju.shah@cemc.com.np"
USER_AGENT = (
    "CU-IR-Coursework-Crawler/1.0 "
    f"(+STW7071CEM student project; contact: {CONTACT_EMAIL})"
)
ROBOTS_URL = f"{BASE_URL}/robots.txt"

REQUEST_DELAY = 2.0        # seconds between requests (raised if robots.txt says so)
REQUEST_TIMEOUT = 20       # seconds
MAX_RETRIES = 3            # retries on 5xx / connection errors
BACKOFF_FACTOR = 2.0       # exponential backoff base
MAX_PAGES = 60             # hard safety stop on pagination (legacy; unused by the
                           # current discovery-based crawl, kept for reference)
MAX_CRAWL_REQUESTS = 90    # safety cap on the breadth-first publication/author
                           # discovery crawl — see src/crawler.py
RESPECT_ROBOTS = True      # never set this to False for the submission

# --- Storage ----------------------------------------------------------------
ROOT = Path(__file__).parent
DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(exist_ok=True)

PUBLICATIONS_FILE = DATA_DIR / "publications.json"
MEMBERS_FILE = DATA_DIR / "members.json"
INDEX_FILE = DATA_DIR / "index.json"
CRAWL_LOG = DATA_DIR / "crawl_log.txt"

# --- Retrieval --------------------------------------------------------------
# Field weights: a query term matching the title matters more than one matching
# an author name, which in turn matters more than one matching the abstract.
FIELD_WEIGHTS = {"title": 3.0, "authors": 2.0, "abstract": 1.0, "year": 1.0}
PHRASE_BONUS = 0.35        # added to score when the raw query appears verbatim
RESULTS_PER_PAGE = 10

# --- Task 2: clustering -----------------------------------------------------
CORPUS_FILE = DATA_DIR / "documents.csv"
CLUSTER_MODEL_FILE = DATA_DIR / "cluster_model.joblib"
CLUSTER_PLOT_FILE = DATA_DIR / "clusters.png"
CLUSTER_ELBOW_FILE = DATA_DIR / "elbow_silhouette.png"
N_CLUSTERS = 3
RANDOM_STATE = 42

# --- Scheduling -------------------------------------------------------------
CRAWL_INTERVAL_DAYS = 7
