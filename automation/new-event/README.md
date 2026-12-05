# Automation: New masjid event

**Input:** a flyer (JPEG, PNG or PDF) dropped into a Google Drive folder.
**Output:** a website event page, a Facebook post, an Instagram post and a WhatsApp broadcast.

```
 Drive "New Events" folder ──► GitHub Action (every 15 min)
                                  │  Claude reads the flyer: title, date, time, place, speakers…
                                  │  and writes the website text, FB post, IG caption, WhatsApp message
                                  ├─► Website (WordPress event or post, with the flyer)
                                  ├─► Facebook Page photo post
                                  ├─► Instagram post (flyer padded to fit Instagram's frame)
                                  └─► WhatsApp template message to every opted-in subscriber
                                  ▼
 Flyer moves to "Published" (or "Needs Review"); its Drive description holds the report and every draft
```

## For volunteers: posting a new event

1. Save the flyer into the **New Events** folder in Google Drive.
2. Optional: add anything the flyer doesn't say in the file's **description**. Right-click the file, choose **File information → Details**, and type something like "Sisters only, bring a dish".
3. Within about 15 minutes, the flyer moves to one of two folders:
   - **Published**: it's live. The file's description lists the links to each post.
   - **Needs Review**: nothing was posted. The description says why, such as a missing or past date. Correct it in the description, or write `approved` if everything is right, then move the flyer back to **New Events**.

A channel that is already posted (✓) never posts twice, even if you move the flyer back.

## Safety checks built in

- Nothing is posted if the flyer has no readable date, or if the date is already past. The flyer goes to **Needs Review** instead.
- Claude is told to use only what's on the flyer. Anything unclear is listed under "PLEASE DOUBLE-CHECK" in the report.
- A channel that isn't set up yet is skipped. Its ready-to-paste text is still in the report.
- If one channel fails, the others still go out, and the flyer goes to **Needs Review** with the error.

---

## One-time setup

Every key and password is stored as a GitHub **secret**, and IDs are stored as **variables**. Add them in the repo under **Settings → Secrets and variables → Actions**. Never paste a key into chat or commit it.

You can set the channels up one at a time. Each one switches on as soon as its settings are added.

### 1. Claude (required)
1. Sign in at https://console.anthropic.com and go to **API keys → Create key**.
2. Save it as secret `ANTHROPIC_API_KEY`.

Reading one flyer costs a few cents.

### 2. Google Drive (required, because it's the trigger)
1. In Google Drive, create three folders: **New Events**, **Published** and **Needs Review**.
2. For WhatsApp, also create a Google Sheet named **WhatsApp Subscribers** with these columns: `Name | Phone | Opted in`.
   - Write each phone number with its country code (for example `+1 404 555 0101`).
   - Put `yes` under **Opted in** only for people who asked to receive messages.
3. Create the service account at https://console.cloud.google.com:
   1. Create a project and enable the **Google Drive API**.
   2. Go to **IAM & Admin → Service accounts → Create**, then open **Keys → Add key → JSON**.
   3. Save the whole JSON file's contents as secret `GOOGLE_SERVICE_ACCOUNT_JSON`.
4. Share the three folders and the Sheet with the service account's email (it ends in `iam.gserviceaccount.com`) as **Editor**.
5. Add these variables. A folder's ID is the last part of its URL (`drive.google.com/drive/folders/<ID>`).
   - `DRIVE_INBOX_FOLDER_ID`
   - `DRIVE_PUBLISHED_FOLDER_ID`
   - `DRIVE_REVIEW_FOLDER_ID`
   - `WHATSAPP_SUBSCRIBERS_SHEET_ID`: from the Sheet's URL (`docs.google.com/spreadsheets/d/<ID>/`)

### 3. Website (WordPress)
1. In WP Admin, create a user for the automation with the **Editor** role.
2. Go to **Users → Profile → Application Passwords**, create one, and save it as secret `WP_APP_PASSWORD`.
3. Add these variables:
   - `WP_URL`: for example `https://yourmasjid.org`
   - `WP_USER`: that user's username
   - `MASJID_WEBSITE_URL`: the address posts should link to
4. Choose where events go with `WP_MODE`:
   - `events_calendar` (the default) needs the free **The Events Calendar** plugin. Events appear on the site's calendar.
   - `post` publishes a normal post. To put it in your "Events" category, set `WP_POST_CATEGORY_ID` to that category's ID.

> Not on WordPress? Wix and Squarespace have no public API for adding events. Tell Claude which platform your site uses and it will add the right connector, or move the site to free GitHub Pages hosting.

### 4. Facebook + Instagram
1. You need a **Facebook Page** for the masjid.
2. Switch your Instagram to a **Professional (Business)** account and link it to the Page: in Instagram, go to **Settings → Account type and tools**, or use Page **Settings → Linked accounts**.
3. In **Meta Business Suite** (business.facebook.com), go to **Settings → Business portfolio** and make sure it owns the Page and the Instagram account.
4. At https://developers.facebook.com, **create an app** of type **Business**, connected to that business portfolio.
5. Make a token that doesn't expire. In **Business Settings → Users → System users**:
   1. Add a system user (Admin).
   2. Assign it the Page and the Instagram account (full control) and the app.
   3. Choose **Generate new token** for the app, with these permissions: `pages_show_list`, `pages_read_engagement`, `pages_manage_posts`, `instagram_basic`, `instagram_content_publish`, `business_management`.
6. That token is a user token. To turn it into the **Page token**, open this address with the token at the end: `https://graph.facebook.com/v23.0/me/accounts?access_token=<token>`. Copy the `access_token` and `id` shown for your Page.
   - Save the Page token as secret `FB_PAGE_ACCESS_TOKEN`.
   - Save the Page `id` as variable `FB_PAGE_ID`.
7. Open `https://graph.facebook.com/v23.0/<FB_PAGE_ID>?fields=instagram_business_account&access_token=<page token>`. Save the `instagram_business_account.id` as variable `IG_USER_ID`.

### 5. WhatsApp broadcast (WhatsApp Business Cloud API)
WhatsApp only lets a business message people with a pre-approved template, and only people who opted in. Meta charges per message (marketing rate, a few cents each in the US; see https://developers.facebook.com/docs/whatsapp/pricing).

1. In the same Meta app, choose **Add product → WhatsApp**.
2. Add a phone number. It must not be in use on the WhatsApp phone app.
3. Verify the business if Meta asks, and add a payment method.
4. In **WhatsApp Manager → Message templates → Create template**, set it up like this:
   - **Category:** Marketing. **Name:** `masjid_event_announcement`. **Language:** English (US).
   - **Header:** Image. Upload any flyer as the sample.
   - **Body:**
     ```
     Assalamu alaikum! You're invited: *{{1}}*

     🗓 {{2}}
     📍 {{3}}

     {{4}}
     ```
   - **Sample values:** `Family Night` · `Saturday, Jan 10 at 7:00 PM` · `Masjid Al-Momineen` · `Food, games and a short talk for the whole family.`
   - **Footer** (recommended): `Reply STOP to unsubscribe`
   - Submit it. Approval usually takes minutes to a day.
5. Give the system user from step 4.5 the WhatsApp account too. Generate a token with `whatsapp_business_messaging` and `whatsapp_business_management`, and save it as secret `WA_ACCESS_TOKEN`.
6. Add these variables:
   - `WA_PHONE_NUMBER_ID`: from **WhatsApp → API Setup**
   - `WA_TEMPLATE_NAME` and `WA_TEMPLATE_LANG`, only if you used a name or language other than `masjid_event_announcement` / `en_US`

### 6. Turn it on
1. Merge this branch into the repository's **default branch**. GitHub only runs scheduled workflows from the default branch.
2. Go to **Actions → New masjid event → Run workflow**, tick **Dry run**, and run it with a test flyer in **New Events**. The run summary shows what Claude read and every draft, and nothing is posted.
3. After that, it runs on its own every 15 minutes.

Optional variables:
- `MASJID_NAME`, `MASJID_ADDRESS` and `MASJID_TIMEZONE`: the defaults are Masjid Al-Momineen, Clarkston, GA, and America/New_York.
- `META_GRAPH_VERSION`: the default is `v23.0`.

> This repository is public, so anyone can read the Actions run logs. They show event drafts and only the last 4 digits of any phone number that failed. Secrets are never shown.

## Running it on a computer

```bash
cd automation/new-event
pip install -r requirements.txt
export ANTHROPIC_API_KEY=...            # or: ant auth login
python -m new_event --flyer flyer.jpg   # prints what Claude read and every draft; posts nothing
python -m pytest tests -q               # offline tests, no keys needed
```
