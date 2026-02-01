# Auto-Boost Facebook & Instagram Page Posts (Meta Marketing API)

Automatically boosts newly published **Facebook Page posts** as **Post Engagement ads** on **Facebook and Instagram**, using the **Meta (Facebook) Marketing API**.

This script is designed for **fully owned assets** (Page + Ad Account) and runs without a Pixel, website, or conversion events.

---

## What This Script Does

- Fetches recent posts from a Facebook Page
- Detects posts that haven’t been boosted yet
- Creates (or reuses) a Post Engagement campaign
- Creates **separate ad sets for Facebook and Instagram**
- Boosts each post using its existing `object_story_id`
- Stores boosted post IDs locally to avoid duplicates

**Objective:** Engagement  
**Buying type:** Auction  
**No Pixel required**

---

## Requirements

- Python 3.9+
- `facebook-business` SDK
- Full admin access to:
  - Facebook Page
  - Ad Account
- A Meta App with Marketing API enabled

---

## Meta App Setup (Important)

This setup matches the **exact authentication flow used in the code**.

### Ownership assumptions

- You are a **master / admin** of the Business Manager
- You **own** the Page and Ad Account
- The app is used only on assets you own

---

## 1. Create a Meta App

1. Go to **Meta for Developers**
2. Click **Create App**
3. Choose **Business** as the app type
4. Set app name and contact email
5. Create the app

---

## 2. Enable Required Product

Inside the app dashboard:

- Add **Marketing API**

No other products are required.

---

## 3. Assign Assets to the App (Business Manager)

This step is mandatory.

1. Go to **Business Settings**
2. Open **Apps**
3. Select your app
4. Assign:
   - **Facebook Page** → Full control
   - **Ad Account** → Manage campaigns

Because the assets are owned by the same Business, no partner approval is required.

---

## 4. Required Permissions

The app (and token) must have **all** of the following permissions:

```
ads_management
ads_read
pages_show_list
pages_read_engagement
pages_manage_ads
```

---

## 5. Access Token Flow 

The script uses a **two-step token strategy**:

1. Initialize with a **User Access Token**
2. Retrieve the **Page Access Token**
3. Re-initialize the API using the Page token

---

## Installation

```bash
pip install facebook-business
```

---

## Running the Script

```bash
python auto_boost_posts.py
```

---

## State Handling

Boosted posts are stored locally in:

```
boosted_posts_<PAGE_ID>.json
```

---

## Disclaimer

This project is not affiliated with or endorsed by Meta.
Use at your own risk and always comply with Meta Ads Policies.
