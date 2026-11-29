# Delivery

Daily Ink emails the EPUB to an address. For Kindles, Amazon converts it and it
appears in the library a few minutes later. Everything secret goes in `.env`,
next to `config.yaml`.

## Kindle

1. **Find each device's address.** Amazon > Content Library > Devices (on some
   Amazon sites: "Manage Your Content and Devices") > Preferences > Personal
   Document Settings. Each Kindle and each Kindle app has its own
   `@kindle.com` address.
2. **Approve the sender.** On the same page, add the address that will send the
   paper to the "Approved Personal Document E-mail List". If you skip this,
   Amazon drops the email without any error. Devices on other Amazon accounts
   need the sender approved on those accounts too.
3. **Fill in `.env`:**

   ```
   KINDLE_EMAIL=first_abc@kindle.com,second_def@kindle.com
   SMTP_USER=you@gmail.com
   SMTP_PASSWORD=abcdefghijklmnop
   ```

   Several devices: separate the addresses with commas. Each device gets its
   own email, so one bad address doesn't stop the others.
4. **Check it:** `dailyink doctor --smtp` logs in to the mail server without
   sending anything.
5. **Send a test:** `dailyink run --ignore-seen`. Make sure the Kindle is on
   Wi-Fi, then wait a few minutes.

To see the paper's headline font on the Kindle: open it, tap **Aa** > **Font**
> **Publisher Font**.

## Sending email

### Gmail (default)

`SMTP_PASSWORD` must be an **app password**, not the normal account password:

1. Turn on 2-Step Verification for the Google account.
2. Go to https://myaccount.google.com/apppasswords, create one named "Daily
   Ink", and copy the 16 letters into `SMTP_PASSWORD` (spaces optional).

### Other providers

Set the server in `config.yaml` and the provider's SMTP password in `.env`:

| Provider | smtp_host | smtp_port |
|---|---|---|
| Gmail | smtp.gmail.com | 465 |
| Outlook / Hotmail | smtp-mail.outlook.com | 587 |
| iCloud | smtp.mail.me.com | 587 |
| Fastmail | smtp.fastmail.com | 465 |
| Zoho | smtp.zoho.com | 465 |

Port 465 uses SSL; anything else uses STARTTLS. Some providers also need an
app-specific password; check their help pages.

## Other e-readers

Kobo, Boox, PocketBook and reMarkable don't take documents by email in the
same way. Two options:

- **No email, synced folder.** Set `email.enabled: false` and point
  `output_dir` at a folder your reader syncs (Dropbox for Kobo, Google Drive
  or Dropbox for Boox, PocketBook Cloud, etc.). Each morning's EPUB lands
  there.
- **Their own email service** where one exists (PocketBook's Send-to-PocketBook
  address, for example): put that address in `KINDLE_EMAIL`. `doctor` warns
  that it isn't a `@kindle.com` address; that's fine.

## Size limit

Amazon accepts attachments up to 50 MB. A typical edition is 1 to 3 MB. If an
edition is too big, set `images: false` or lower `max_articles`.
