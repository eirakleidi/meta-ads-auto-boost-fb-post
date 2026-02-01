

#--------------------
import os
import json
import logging
from datetime import datetime, timedelta

from facebook_business.api import FacebookAdsApi
from facebook_business.adobjects.adaccount import AdAccount
from facebook_business.adobjects.page import Page
from facebook_business.adobjects.campaign import Campaign
from facebook_business.adobjects.adset import AdSet
from facebook_business.adobjects.adcreative import AdCreative
from facebook_business.adobjects.ad import Ad
from facebook_business.adobjects.user import User

# ============= CONFIG =====================


APP_ID = "INSERT_YOUR_OWN"
APP_SECRET = "INSERT_YOUR_OWN"


USER_ACCESS_TOKEN = (
    "INSERT_YOUR_OWN"
)

AD_ACCOUNT_ID = "INSERT_YOUR_OWN"
PAGE_ID = "INSERT_YOUR_OWN"

LOOKBACK_HOURS = 70 # However many

# Budget per platform (FB + IG) – account currency is EUR
LIFETIME_BUDGET_EUR = 6.5 # Whatever
LIFETIME_BUDGET_MINOR = int(LIFETIME_BUDGET_EUR * 100)  # cents
LIFETIME_DAYS = 7 # Whatever

COUNTRIES = ["GB", "US", "DE", "CH", "BE"] # Whatever

CUSTOM_AUDIENCE_IDS = [
"INSERT_YOUR_OWN"
]

CAMPAIGN_NAME = "AUTO BOOST POST – Post Engagement (No Pixel)"

STATE_FILE = f"boosted_posts_{PAGE_ID}.json"
LOG_FILE = "auto_boost_log.txt"


# ============= LOGGING SETUP ==============

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler()
    ],
)

logger = logging.getLogger(__name__)


# ============= HELPERS ====================

def fb_datetime(dt: datetime) -> str:
    """Format datetime in FB API format."""
    return dt.strftime("%Y-%m-%dT%H:%M:%S+0000")


def load_boosted_posts():
    if not os.path.exists(STATE_FILE):
        logger.info(f"No state file found ({STATE_FILE}), starting fresh.")
        return set()
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        logger.info(f"Loaded state file {STATE_FILE} with {len(data)} items.")
        return set(data)
    except Exception as e:
        logger.error(f"Failed to load state file {STATE_FILE}: {e}")
        return set()


def save_boosted_posts(post_ids):
    try:
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(list(post_ids), f, ensure_ascii=False, indent=2)
        logger.info(f"Saved state file with {len(post_ids)} boosted posts.")
    except Exception as e:
        logger.error(f"Failed to save state file {STATE_FILE}: {e}")


def init_api_with_user_token():
    logger.info("Initializing FacebookAdsApi with USER token...")
    FacebookAdsApi.init(APP_ID, APP_SECRET, USER_ACCESS_TOKEN)
    logger.info("FacebookAdsApi.init (USER token) completed.")


def get_page_access_token_from_me(page_id: str) -> str:
    """
    me = User(fbid='me'); me.get_accounts(...)
   finds page access token for PAGE_ID.
    """
    logger.info(f"Looking up Page access token for page {page_id} via User.get_accounts()...")
    me = User(fbid="me")
    accounts = me.get_accounts(
        fields=["id", "name", "access_token"],
        params={"limit": 100},
    )

    pages = list(accounts)
    logger.info(f"User.get_accounts returned {len(pages)} pages.")

    for page in pages:
        if page.get("id") == page_id:
            token = page.get("access_token")
            logger.info(
                f"Found matching page: id={page_id}, "
                f"name={page.get('name')}. Page token length: {len(token) if token else 0}"
            )
            if not token:
                raise RuntimeError("Page found but no access_token field present.")
            return token

    raise RuntimeError(
        f"Page {page_id} not found in User.get_accounts(). "
        f"Make sure your USER token has pages_show_list/pages_read_engagement and "
        f"that your profile has access to this Page."
    )


def init_api_with_page_token(page_token: str):
    logger.info("Re-initializing FacebookAdsApi with PAGE access token...")
    FacebookAdsApi.init(APP_ID, APP_SECRET, page_token)
    logger.info("FacebookAdsApi.init (PAGE token) completed.")


def check_page_access(page_id: str) -> bool:
    """
    Basic sanity check: Page(page_id).api_get(fields=['id','name']).
    """
    logger.info(f"Checking basic access to Page {page_id} via Page.api_get(id,name)...")
    page = Page(page_id)
    try:
        info = page.api_get(fields=["id", "name"])
        logger.info(f"✅ Page access OK: id={info.get('id')}, name={info.get('name')}")
        return True
    except Exception as e:
        logger.exception(f"❌ Page basic access FAILED for {page_id}: {e}")
        return False


def get_recent_page_posts(page_id: str, since_hours: int = 24):
    """
    Returns posts for the page in the last X hours using Page.get_posts().
    """
    logger.info(f"Fetching posts for page {page_id} in the last {since_hours} hours...")

    since_dt = datetime.utcnow() - timedelta(hours=since_hours)
    since_ts = int(since_dt.timestamp())

    logger.info(
        f"Computed since timestamp: {since_ts} "
        f"({since_dt.isoformat()} UTC). Will call Page.get_posts()."
    )

    page = Page(page_id)
    try:
        cursor = page.get_posts(
            fields=["id", "created_time", "message", "permalink_url"],
            params={"since": since_ts},
        )
        data = list(cursor)
        logger.info(
            f"Fetched {len(data)} posts from page {page_id} "
            f"in the last {since_hours} hours."
        )
        return data
    except Exception as e:
        logger.exception(
            f"Error while fetching posts for page {page_id} with since={since_ts}: {e}"
        )
        raise


def ensure_campaign(ad_account: AdAccount) -> str:
    """
    Finds or creates a campaign for boosting posts.
    Uses OUTCOME_ENGAGEMENT objective + non-CBO
    (is_adset_budget_sharing_enabled=False).
    """
    logger.info(f"Ensuring campaign '{CAMPAIGN_NAME}' exists...")
    existing = ad_account.get_campaigns(
        fields=[Campaign.Field.id, Campaign.Field.name, Campaign.Field.objective],
        params={"effective_status": ["ACTIVE", "PAUSED"]},
    )

    for camp in existing:
        if camp[Campaign.Field.name] == CAMPAIGN_NAME:
            logger.info(
                f"Found existing campaign: {camp[Campaign.Field.id]} "
                f"(objective={camp.get(Campaign.Field.objective)})"
            )
            return camp[Campaign.Field.id]

    logger.info(
        "Campaign not found, creating new one with OUTCOME_ENGAGEMENT and "
        "is_adset_budget_sharing_enabled=False..."
    )
    campaign = ad_account.create_campaign(
        fields=[],
        params={
            "name": CAMPAIGN_NAME,
            "objective": "OUTCOME_ENGAGEMENT",  # ODAX Engagement
            "status": "ACTIVE",
            "special_ad_categories": [],
            "is_adset_budget_sharing_enabled": False,
        },
    )
    logger.info(
        f"Created new campaign: {campaign['id']} with objective OUTCOME_ENGAGEMENT"
    )
    return campaign["id"]


def build_targeting_base():
    targeting = {
        "geo_locations": {
            "countries": COUNTRIES
        },
        "age_min": 18,
        "age_max": 65,
    }

    if CUSTOM_AUDIENCE_IDS:
        logger.info(f"Adding {len(CUSTOM_AUDIENCE_IDS)} custom audiences to targeting.")
        targeting["custom_audiences"] = [{"id": cid} for cid in CUSTOM_AUDIENCE_IDS]
    else:
        logger.info("No custom audiences configured in CUSTOM_AUDIENCE_IDS.")

    return targeting

def create_adset_for_post(ad_account: AdAccount, campaign_id: str, full_post_id: str, platform: str):
    now = datetime.utcnow() + timedelta(minutes=10)
    end = now + timedelta(days=LIFETIME_DAYS)
    targeting = build_targeting_base()

    if platform == "facebook":
        targeting.update({
            "publisher_platforms": ["facebook"],
            "facebook_positions": [
                "feed",
                "profile_feed",
                #"marketplace",
                "story",
                "facebook_reels",
                "facebook_reels_overlay",
                "instream_video",
                #"video_feeds",
                "search",
                "right_hand_column",
                "instant_article",
                "biz_disco_feed",
                "notification"
            ]
        })
        name_suffix = "FB"
    elif platform == "instagram":
        targeting.update({
            "publisher_platforms": ["instagram"],
            "instagram_positions": [
                "stream",
                "profile_feed",
                "story",
                "reels",
                "profile_reels",
                "explore",
                "explore_home",
                "ig_search",
                "reels_overlay",
                "igtv"
            ]
        })
        name_suffix = "IG"
    else:
        raise ValueError("platform must be 'facebook' or 'instagram'")

    logger.info(
        f"Creating {name_suffix} AdSet for post {full_post_id} | "
        f"Budget: {LIFETIME_BUDGET_EUR}€ / {LIFETIME_DAYS} days | "
        f"Start: {fb_datetime(now)} | End: {fb_datetime(end)}"
    )

    adset = ad_account.create_ad_set(
        fields=[],
        params={
            "name": f"AutoBoost {name_suffix} – {full_post_id}",
            "campaign_id": campaign_id,
            "destination_type": "ON_POST",
            "optimization_goal": AdSet.OptimizationGoal.post_engagement,
            "billing_event": AdSet.BillingEvent.impressions,
            "bid_strategy": "LOWEST_COST_WITHOUT_CAP",
            "lifetime_budget": LIFETIME_BUDGET_MINOR,
            "start_time": fb_datetime(now),
            "end_time": fb_datetime(end),
            "targeting": targeting,
            "promoted_object": {"page_id": PAGE_ID},
            "status": AdSet.Status.active,
        },
    )

    logger.info(f"Created {name_suffix} AdSet ID: {adset['id']} for post {full_post_id}")
    return adset["id"]



def create_ad_for_post(ad_account: AdAccount, adset_id: str, full_post_id: str):
    """
    Creates creative + ad that boosts the existing post via object_story_id.
    Works for photos, videos, carousels, reels that exist as page posts, etc.
    """
    logger.info(f"Creating Ad Creative for post {full_post_id} (AdSet {adset_id})...")
    creative = ad_account.create_ad_creative(
        fields=[],
        params={
            "name": f"Creative {full_post_id}",
            "object_story_id": full_post_id,
        },
    )

    logger.info(
        f"Created Creative {creative['id']} for post {full_post_id}, creating Ad..."
    )

    ad = ad_account.create_ad(
        fields=[],
        params={
            "name": f"Ad {full_post_id}",
            "adset_id": adset_id,
            "creative": {"creative_id": creative["id"]},
            # put "PAUSED" if you want to manually review before running
            "status": Ad.Status.active,
        },
    )

    logger.info(f"Created Ad {ad['id']} for post {full_post_id} in AdSet {adset_id}")
    return ad["id"]


def main():
    logger.info("========== Auto Boost Run Started ==========")
    logger.info(f"Ad Account: {AD_ACCOUNT_ID}, Page: {PAGE_ID}")

    # 0) Init with USER token, grab page token via User.get_accounts, then re-init with page token.
    init_api_with_user_token()
    page_token = get_page_access_token_from_me(PAGE_ID)
    init_api_with_page_token(page_token)

    # 1) Basic page access check
    if not check_page_access(PAGE_ID):
        logger.error(
            "Stopping run because basic Page access failed. "
            "Check token permissions / business assets."
        )
        logger.info("========== Auto Boost Run Finished (page access error) ==========")
        return

    boosted_posts = load_boosted_posts()
    logger.info(f"Loaded {len(boosted_posts)} boosted posts from state file.")

    # 2) Fetch posts
    posts = get_recent_page_posts(PAGE_ID, since_hours=LOOKBACK_HOURS)

    if not posts:
        logger.info("No posts found in the lookback window.")
        logger.info("========== Auto Boost Run Finished (no posts) ==========")
        return

    # 3) Filter only new ones (not previously boosted)
    posts_to_boost = [p for p in posts if p["id"] not in boosted_posts]
    logger.info(
        f"Total posts in lookback window: {len(posts)} | "
        f"Already boosted: {len(boosted_posts)} | "
        f"To boost in this run: {len(posts_to_boost)}"
    )

    if not posts_to_boost:
        logger.info("No *new* posts to boost in this run.")
        logger.info("========== Auto Boost Run Finished (nothing to do) ==========")
        return

    # 4) Ad account & campaign
    logger.info(f"Creating AdAccount object for {AD_ACCOUNT_ID}...")
    ad_account = AdAccount(AD_ACCOUNT_ID)

    try:
        campaign_id = ensure_campaign(ad_account)
    except Exception as e:
        logger.exception(
            "Could not ensure campaign. "
            "This is probably a permissions issue on the ad account."
        )
        logger.info("========== Auto Boost Run Finished (campaign error) ==========")
        return

    new_boosts = 0

    # 5) Loop posts and boost each
    for post in posts_to_boost:
        full_post_id = post["id"]  # PAGEID_POSTID
        permalink = post.get("permalink_url")
        created_time = post.get("created_time")

        logger.info(
            f"--- Handling NEW post {full_post_id} "
            f"(created: {created_time}, url: {permalink}) ---"
        )

        try:
            logger.info(f" Boosting new post: {full_post_id}")

            # FB ad set + ad
            fb_adset_id = create_adset_for_post(
                ad_account=ad_account,
                campaign_id=campaign_id,
                full_post_id=full_post_id,
                platform="facebook",
            )
            fb_ad_id = create_ad_for_post(
                ad_account=ad_account,
                adset_id=fb_adset_id,
                full_post_id=full_post_id,
            )

            # IG ad set + ad
            ig_adset_id = create_adset_for_post(
                ad_account=ad_account,
                campaign_id=campaign_id,
                full_post_id=full_post_id,
                platform="instagram",
            )
            ig_ad_id = create_ad_for_post(
                ad_account=ad_account,
                adset_id=ig_adset_id,
                full_post_id=full_post_id,
            )

            boosted_posts.add(full_post_id)
            new_boosts += 1

            logger.info(
                f"Successfully boosted post {full_post_id} "
                f"(FB AdSet {fb_adset_id} / Ad {fb_ad_id}, "
                f"IG AdSet {ig_adset_id} / Ad {ig_ad_id})"
            )

        except Exception as e:
            logger.exception(f"Error while boosting post {full_post_id}: {e}")

    save_boosted_posts(boosted_posts)

    logger.info(f"Boosted {new_boosts} new posts in this run.")
    logger.info("========== Auto Boost Run Finished ==========")


if __name__ == "__main__":
    main()
