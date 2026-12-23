# The Morning Fold

A personal daily newspaper for a stock Kindle. Every morning GitHub builds an EPUB from your news feeds (front page cover, a Today page with SF and San Jose weather, word of the day, a 中文 word from 法律中文, on this day, a fun fact and three stretches, then news sections, a cartoon, a sudoku and a headline word search) and emails it to your Kindle. No server, nothing to keep running.

Inspired by [Dayfold](https://github.com/JonathanLemes/dayfold).

## Setup (about 15 minutes, once)

### 1. Put the code on GitHub
1. Make a new **private** repository on github.com (e.g. `daily-paper`).
2. Upload everything in this folder to it, including the hidden `.github` folder. (On a Mac: unzip, then drag the folder contents onto the repo's "uploading an existing file" page. If `.github` doesn't show in Finder, press Cmd+Shift+. to show hidden files.)

### 2. Make an iCloud app-specific password
Send to Kindle needs an email account to send from. An **app-specific password** is a separate password just for this, so your real Apple password is never stored anywhere.
1. Make sure iCloud Mail is on (Settings → your name → iCloud → iCloud Mail) and note your @icloud.com address.
2. Go to account.apple.com → **Sign-In and Security** → **App-Specific Passwords**, create one named "kindle paper", and copy it.

### 3. Let that address send to your Kindle
1. amazon.com → **Manage Your Content and Devices** → **Preferences** → **Personal Document Settings**.
2. Note your Kindle's **Send-to-Kindle email** (something@kindle.com).
3. Under **Approved Personal Document E-mail List**, add your @icloud.com address.

### 4. Add secrets to the repo
Repo → **Settings** → **Secrets and variables** → **Actions** → **New repository secret**:

| Name | Value |
|---|---|
| `SMTP_USER` | your Apple ID email (what you sign in to iCloud with) |
| `SMTP_PASSWORD` | the app-specific password from step 2 |
| `SMTP_FROM` | your @icloud.com address (only needed if it's different from SMTP_USER) |
| `KINDLE_EMAIL` | your @kindle.com address |

### 5. Print the first edition
Repo → **Actions** → **Daily paper** → **Run workflow**. In a couple of minutes it shows up on your Kindle. After that it arrives every morning around 5:40 am.

## Changing things
Everything lives in `config.yaml`, which you can edit right on github.com:
- **name / tagline**: the nameplate on the cover.
- **sections**: add or remove feeds. Any site with an RSS feed works.
- **fulltext**: `true` pulls the whole article; `false` gives the summary and a link (use for paywalled sites like the NYT).
- **max_stories**: stories per section.
- **today**: weather cities (any latitude/longitude), and switches for each Today item. The Chinese word reads straight from the legal-chinese repo, so new cards you add there show up automatically.
- **delivery time**: the `cron` line in `.github/workflows/daily.yml` (it's in UTC; Pacific is UTC−8 in winter, −7 in summer).

## Notes
- GitHub turns off scheduled runs in a repo after 60 days with no commits. If papers stop, edit anything in the repo (or press Run workflow) to wake it.
- If a feed breaks, the paper still prints with the others; check the run's log in the Actions tab to see which one failed.
- Articles are for your own reading. Each story links back to its source.

## Run it on your Mac instead
```
pip3 install -r requirements.txt
python3 paper.py            # writes editions/<name> <date>.epub
```
