# Portfolio Job Board

A searchable page of open jobs at portfolio companies. It refreshes itself every morning and is hosted free on GitHub Pages.

**How it works**

- `companies.csv` lists every company on the board and where its jobs come from.
- For 14 companies, a script pulls jobs each day from their hiring systems (Greenhouse, Lever, Ashby, Workable, Breezy, Workday).
- For 7 companies with no feed, a headless browser reads their careers pages each day using the rules in `scrapers.json`.
- For the remaining 6 (Atomic, Coworked, Esusu, Lumu, Subject, Furl), jobs are typed into `manual_jobs.csv`, which should be refreshed before each newsletter.
- The page itself is in the `docs` folder. Applications always go to the company's own site.

---

## One-time setup (about 20 minutes)

### 1. Create the repository

1. Sign in to GitHub and click **+** (top right) → **New repository**.
2. Name it `portfolio-jobs`. Choose **Public** (free GitHub Pages requires a public repository; nothing private is in these files).
3. Leave every other option alone and click **Create repository**.

### 2. Upload the files

1. On the new repository's page, click **uploading an existing file**.
2. Unzip `portfolio-jobs.zip` on your computer. Open the `portfolio-jobs` folder, select everything inside it, and drag it into the browser window. You should see `companies.csv`, `manual_jobs.csv`, `README.md` and the `docs`, `scripts` and `tests` folders.
3. Click **Commit changes**.

The `.github` folder is hidden on most computers, so it usually doesn't upload this way. Add it by hand:

1. Click **Add file** → **Create new file**.
2. In the name box, type exactly `.github/workflows/refresh.yml` (the slashes create the folders).
3. Open `refresh.yml` from the zip in any text editor, copy everything, and paste it into the large box.
4. Click **Commit changes**.

### 3. Let the daily refresh save its work

1. Go to **Settings** → **Actions** → **General**.
2. Under **Workflow permissions**, choose **Read and write permissions** and click **Save**.

### 4. Turn on the website

1. Go to **Settings** → **Pages**.
2. Under **Build and deployment**, set **Source** to **Deploy from a branch**, **Branch** to `main`, and the folder to `/docs`. Click **Save**.
3. After a minute or two, the page shows your link: `https://YOUR-USERNAME.github.io/portfolio-jobs/`.

### 5. Run the first refresh

1. Go to the **Actions** tab. If asked, click **I understand my workflows, go ahead and enable them**.
2. Click **Refresh job board** on the left, then **Run workflow** → **Run workflow**.
3. It takes about a minute. A green check means it worked. Reload your job board link; the count at the top should jump as the automatic companies' jobs come in.

From now on it runs every morning on its own.

### 6. Optional: use your own web address

To use something like `jobs.theopportunityfund.com`:

1. Ask whoever manages your website's domain to add a **CNAME** record: name `jobs`, value `YOUR-USERNAME.github.io`.
2. In **Settings** → **Pages** → **Custom domain**, enter `jobs.theopportunityfund.com` and click **Save**. Tick **Enforce HTTPS** once it becomes available (can take up to a day).

---

## Day to day

### Failure alerts

When a refresh fails, it opens an issue titled **Job board refresh failed** on the repository's Issues tab, naming the company and the reason. GitHub emails everyone watching the repository about it. To get these emails, click **Watch** at the top of the repository and choose **All Activity** (or **Custom → Issues**). If it fails again before it's fixed, the same issue gets a comment instead of a new issue, and the next successful refresh closes it automatically. If the Issues tab is missing, turn it on under **Settings → General → Features → Issues**.

Sites sometimes have a bad day, so the board has a safety net: if a company's jobs can't be read but were read successfully in the last 7 days, the board keeps showing that company's most recent jobs, and no alert is sent. You only get an alert when a company has failed for longer than that, or has never worked.

When you do get one, open the run linked in the issue (or the failed run on the **Actions** tab) and expand **Collect jobs** to see which company failed and why. Usually the company switched hiring systems, renamed its account, or redesigned its careers page; update that company's row in `companies.csv` (or its rule in `scrapers.json`). For a scraped page, the message also says what the page showed, which makes it easy to spot a security check.

### Updating the spreadsheet companies (before each newsletter, ~5 minutes)

Six companies post jobs where automated reading is blocked (Built In, Wellfound, or a site security check), or have no jobs right now:

| Company | Check here |
|---|---|
| Atomic | builtin.com/company/atomic-invest/jobs |
| Coworked | builtin.com/company/coworked-inc/jobs |
| Esusu | esusurent.com/careers |
| Lumu | lumu.io/careers |
| Subject | wellfound.com/company/trysubject/jobs |
| Furl | furl.ai/careers |

1. Click `manual_jobs.csv`, then the pencil icon to edit it in the browser. Or edit it in Excel and upload it again with **Add file** → **Upload files** (keep the same file name).
2. Add, remove or update rows. Columns:
   - `company`: must match the name in `companies.csv` exactly
   - `title`, `location`
   - `remote`: `yes`, `hybrid`, `no` or blank
   - `team`: optional, e.g. Engineering, Sales
   - `apply_url`: the link candidates should click (must start with `https://`)
   - `date_added`: `YYYY-MM-DD` (jobs from the last 14 days show a "New" label)
   - `show`: `yes`, or `no` to hide a row without deleting it
3. Commit. The board updates within a couple of minutes.

The spreadsheet also holds backup rows for the scraped companies (below). They're only shown if that company's page can't be read.

### Scraped companies

These 7 companies' careers pages are read automatically every day:

| Company | Page |
|---|---|
| Afriex | afriex.com/careers |
| Ellis | ellis.ai/careers |
| Emerge Career | ycombinator.com/companies/emerge-career/jobs |
| Heru | heru.app/careers |
| Measured | ycombinator.com/companies/measured/jobs |
| OnTop | getontop.com/open-roles |
| Zoe Financial | zoefinancial.com/careers |

Scraping depends on each page's layout. If a company redesigns its careers page, the rule may stop finding jobs. When a page can't be read or suddenly shows zero jobs, three things happen: you get the failure email, the board shows that company's backup rows from `manual_jobs.csv` instead, and the **Collect jobs** step names the company. Fixing it means updating that company's selectors in `scrapers.json`; Claude or any developer can do that in a few minutes by opening the page and checking where the job titles now sit.

A company that really has no openings will also trigger the email. If that's expected, set its `include` value in `companies.csv` to `no` until it's hiring again.

### Adding or removing a company

Edit `companies.csv`:

- To hide a company, change its `include` value to `no`.
- To add a company with a feed, add a row with its `ats` (`greenhouse`, `lever`, `ashby`, `workable`, `breezy` or `workday`) and `account` name, the part of its job-board address after the domain (e.g. `jobs.lever.co/finix` → `finix`).
- To add a company without a feed, set `ats` to `manual` and add its jobs to `manual_jobs.csv`. (Scraping a new company's page needs a rule in `scrapers.json` and `ats` set to `scrape`.)

### Branding

The page uses the Open Opportunity Fund palette (navy, teal, slate, cream and mist), Tiempos Headline for headings and Manrope for body text, with Arial as the fallback. The font files are in `docs/fonts`.

To finish the branding, download the white one-line word mark from Box (Marketing → OOF Logo → `Open Opportunity Fund SVG WHITE.svg`), rename it `logo-white.svg`, and upload it into the `docs` folder. Until then the header shows the fund name as text. The logo file name is set in `docs/config.js`.

The same file also holds the intro sentence and an optional referral note.

### Linking from the newsletter

Add tracking tags so you can see visits from each issue in any web analytics tool, for example:

`https://jobs.theopportunityfund.com/?utm_source=newsletter&utm_campaign=2027-q1`

Filtered views can also be shared. Pick filters on the page and copy the address bar, e.g. a link that opens on remote engineering roles only.
