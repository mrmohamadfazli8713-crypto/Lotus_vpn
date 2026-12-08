# Lotus VPN Telegram Bot (Railway)

This is the Python/aiogram version of the Lotus VPN Telegram bot, prepared to run as a Railway worker.

## Deploy to Railway

1. Upload the contents of this ZIP to the root of your GitHub repository (not the ZIP file itself).
2. In Railway, create/select a service from that GitHub repository.
3. Railway should detect `requirements.txt` and install the dependencies.
4. The `Procfile` starts the bot as a worker with `python main.py`.
5. In Railway, open **Service → Variables** and add:
   - `BOT_TOKEN`: a newly generated Telegram bot token from BotFather
   - `ADMIN_IDS`: Telegram numeric user IDs separated by commas
   - `CARD_NUMBER`: payment card number shown to customers
   - `CARD_OWNER`: payment card owner name
   - `DATABASE_PATH`: `/app/data/lotus_vpn.db` (recommended when using a Railway Volume)

## Persistent database

SQLite data is stored in `DATABASE_PATH`. To keep users, plans, and orders after redeploys:
- Add a Railway Volume to this service.
- Set its mount path to `/app/data`.
- Set `DATABASE_PATH=/app/data/lotus_vpn.db`.

Without a mounted volume, the SQLite database may be lost when the service is recreated or redeployed.

## Important

- This is a polling Telegram bot, so deploy it as a **worker**, not as a public web server.
- The bot token that was embedded in the original uploaded file has been removed from this package. Revoke it in BotFather and use a new token in Railway Variables.
- Do not upload `.env` files or real credentials to GitHub.
