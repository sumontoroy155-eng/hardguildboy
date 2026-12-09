# BMN GUILD GLORY BOT

A safe Guild Glory tracker starter for Railway. It supports admin-entered guild/member stats and a documented extension point for an authorized data provider.

## Deploy
1. Push every file and the `templates/` folder to the root of a GitHub repository.
2. Create a Railway project from that repository.
3. Add a Railway Volume and mount it at `/data`.
4. Add Variables:
   - `SECRET_KEY`: long random secret
   - `ADMIN_PASSWORD`: a strong admin password
   - `DB_PATH`: `/data/guilds.db`
5. Deploy, then open `/admin/login`.

## Important
This starter does not scrape Free Fire, generate guest accounts, bypass login, or use private game endpoints. It does not claim live/official Glory data. Manual entries are labelled as manual. Automatic syncing can only be added when you have an official, authorized API and its documentation. Never enter Free Fire passwords, access tokens, or session cookies.
