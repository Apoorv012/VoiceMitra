# Deploying VoiceMitra to the cloud

How the pieces fit once deployed:

```mermaid
flowchart LR
  subgraph oracle["Oracle Cloud ARM server: Docker"]
    caddy["Caddy, /opt/edge<br/>HTTPS, ports 80 + 443"] --> app["api, /opt/voicemitra<br/>this repo's image"]
    caddy -.-> other["other projects<br/>/opt/..."]
  end
  browser["Browsers"] --> web["voicemitra.apoorvm.com<br/>Vercel, web/<br/>homepage + all screens"]
  web -- "/api/* forwarded" --> caddy
  browser -. "WebSockets, direct" .-> caddy
  phones["Phone apps<br/>Android, iPhone"] --> caddy
  app --> atlas[("MongoDB Atlas<br/>Mumbai")]
  app --> ext["LiveKit Cloud, Sarvam,<br/>Gemini, Firebase"]
```

- **Backend:** one Docker container. One instance on purpose: live calls and the dose/reminder timers are kept in
  memory. Never run a second server against the same database: both would send the reminders.
- **Caddy is the server's one front door**, shared by every project on it (`deploy/edge/`). It gets and renews the HTTPS
  certificates itself, and reaches each project by name over a Docker network called `edge`. It is a separate compose
  project, started by hand, so deploying one project never restarts or breaks another.
- **Open ports:** 22 (SSH), 80 and 443 TCP, and 443 UDP (HTTP/3). Call audio goes through LiveKit Cloud, not this server.
- **The server is ARM**, so the image is built for ARM (`linux/arm64`) and doesn't run on an x86 server.
- **CI/CD:** `.github/workflows/backend.yml`. Pull request: tests. Push to `main` (backend files): tests →
  image on `ghcr.io/apoorv012/voicemitra-api` → deploy over SSH → wait for `/health/ready` → roll back to
  the previous image if it doesn't come up. The deploy job is skipped until the variable `DEPLOY_ENABLED` is `true`.
- **Web:** Vercel builds `web/` itself on every push that changes it (`web/vercel.json`).

Two hostnames (decided):

| Host | What | Who uses it |
|---|---|---|
| `voicemitra.apoorvm.com` | The website on Vercel: homepage, log in, and every screen (patient, caregiver, doctor, operator) | Browsers |
| `voicemitra-api.apoorvm.com` | The API only (FastAPI), through Caddy | The website, and the phone apps |

The phone apps only ever talk to the API host, never to the website.

Commands marked *PC* run in the repo folder, in PowerShell or Git Bash, except step 6, which is written for **PowerShell**.
Set these once per window. PowerShell:

```powershell
$KEY = "C:\path\to\your-oracle-key"; $SERVER = "ubuntu@<server ip>"
```

Git Bash:

```bash
KEY=/c/path/to/your-oracle-key; SERVER=ubuntu@<server ip>
```

Type `"${SERVER}:"` exactly, with the braces and the colon. Without the colon, `scp` makes a local file called
`ubuntu@<server ip>` instead of copying to the server.

---

## 1. MongoDB Atlas (you, any time)

1. <https://cloud.mongodb.com> → create a project `VoiceMitra` → **Create cluster** → **M0 (free)**,
   provider **AWS**, region **Mumbai (ap-south-1)**.
2. **Database Access** → add user `voicemitra`, a generated password, role *Read and write to any database*.
3. **Network Access** → the server's IP goes here (step 4). Don't use `0.0.0.0/0`.
4. **Connect → Drivers** → copy the `mongodb+srv://...` string. It goes in the server's `.env` as `MONGODB_URI`.

Moving today's data over is optional: you can start fresh and seed instead. To copy it (needs
[MongoDB Database Tools](https://www.mongodb.com/try/download/database-tools)):

```bash
mongodump --db voicemitra --out dump
```
```bash
mongorestore --uri "<the mongodb+srv string>" --nsInclude "voicemitra.*" dump
```

## 2. The server (Oracle Cloud)

An **Ubuntu** instance on the ARM shape (`VM.Standard.A1.Flex`), in an Indian region if possible: the database is in
Mumbai, and distance adds delay to every turn of a call. Two things to know about Oracle's
[free tier](https://docs.oracle.com/en-us/iaas/Content/FreeTier/resourceref.htm) (checked 2026-12-13):

- It covers **2 OCPUs and 12 GB** of ARM in total. A bigger instance on a free account may be shut down.
- Oracle may take back a free instance that stays under 20% CPU, network *and* memory for 7 days. VoiceMitra alone is that
  idle. Upgrading to Pay As You Go (with a budget alert) is the usual way around it, though Oracle doesn't promise it.

In the instance's network security list, allow TCP 22, 80 and 443 and UDP 443 from anywhere.

*PC:* copy the setup script over and log in.

```bash
scp -i "$KEY" deploy/bootstrap-server.sh "${SERVER}:"
```
```bash
ssh -i "$KEY" "$SERVER"
```

*Server:* look around (expect `aarch64`), then run it. It installs Docker, adds swap and security updates, and creates
`/opt/edge`, `/opt/voicemitra` and the `edge` network.

```bash
uname -m; nproc; free -h; df -h /
```
```bash
sudo bash bootstrap-server.sh
```

Log out (`exit`) and back in, so that your user may use Docker, then check:

```bash
docker run --rm hello-world
```

## 3. Test the firewall

*Server:* start a throwaway Caddy, then open `http://<server ip>` in a browser. You should see its welcome page.

```bash
docker run --rm -d --name porttest -p 80:80 caddy:2
```
```bash
docker stop porttest
```

There are two firewalls: Oracle's security list (above) and `iptables` on the server, where Oracle's Ubuntu image blocks
everything but SSH. Docker adds its own rules for the ports it publishes, so the second one normally isn't in the way.
Never flush `iptables` (`iptables -F`): it can lock you out.

## 4. Let the server into Atlas

Atlas → **Network Access** → add the server's IP, and delete the IP of any old server: cloud providers hand old addresses
to other people.

## 5. Secrets on the server

*PC:* copy `deploy/server.env.example` to `server.env` **outside the repo** (the repo is public), fill it in (the Atlas
string from step 1, the other keys from your local `.env`), and send it with the Firebase key:

```bash
scp -i "$KEY" C:/path/to/server.env "${SERVER}:/opt/voicemitra/.env"
```
```bash
scp -i "$KEY" "C:/path/to/<firebase key>.json" "${SERVER}:/opt/voicemitra/secrets/firebase.json"
```
```bash
ssh -i "$KEY" "$SERVER" "chmod 600 /opt/voicemitra/.env && chmod 644 /opt/voicemitra/secrets/firebase.json"
```

The Firebase key is 644, not 600, because the app runs as its own user inside the container and couldn't read it
otherwise (phones would then silently not ring). It stays private on the server: only `ubuntu` can enter `secrets/`.

Delete the local `server.env` afterwards.

## 6. GitHub: deploy key, settings, first deploy

GitHub gets its own SSH key, so yours never leaves your PC. *PC, in PowerShell:*

```powershell
$DKEY = "$HOME\.ssh\voicemitra-deploy"; ssh-keygen -t ed25519 -f $DKEY -N "" -C "github-actions deploy"
```
```powershell
$pub = Get-Content "$DKEY.pub"; ssh -i $KEY $SERVER "echo '$pub' >> ~/.ssh/authorized_keys"
```

This should print `works`:

```powershell
ssh -i $DKEY -o IdentitiesOnly=yes $SERVER "echo works"
```

Store these as **secrets**, not variables (Settings → Secrets and variables → Actions): the repo is public, so its
workflow logs are too, and GitHub hides only secrets in them.

```powershell
Get-Content -Raw $DKEY | gh secret set DEPLOY_SSH_KEY
```
```powershell
gh secret set DEPLOY_HOST --body "<server ip>"
```
```powershell
$hostKey = ssh -i $KEY $SERVER "cat /etc/ssh/ssh_host_ed25519_key.pub"; gh secret set DEPLOY_KNOWN_HOSTS --body "<server ip> $hostKey"
```

That one pins the server's identity so a deploy can't be redirected to another machine. Run it once, right after
creating the server. (It reads the key over your own login because Windows' `ssh-keyscan` returned nothing for this server.) The
login user is `ubuntu`; for another one, set the secret `DEPLOY_USER`.

Finally, switch deploys on. This one is a variable, because the job has to read it before it starts:

```powershell
gh variable set DEPLOY_ENABLED --body "true"
```

Then push a backend change to `main` (or **Actions → Backend → Run workflow**). When it's green, check on the server:

```bash
curl http://127.0.0.1:8000/health/ready
```

It should say `{"status":"ok","version":"<commit>"}`.

## 7. DNS (Cloudflare)

Add an **A** record: name `voicemitra-api`, the server's IP, proxy **off** (grey cloud, "DNS only"), so Caddy can get its own
certificate. Delete any older record with that name first, and don't add an AAAA record. Wait until this shows the
server's IP:

```bash
nslookup voicemitra-api.apoorvm.com 1.1.1.1
```

## 8. Caddy

Only once step 7 shows the right IP: Caddy asks for the certificate as soon as it starts, and failed attempts are
rate-limited. *PC:*

```bash
scp -i "$KEY" -r deploy/edge/docker-compose.yml deploy/edge/conf "${SERVER}:/opt/edge/"
```

*Server:* start it and watch for `certificate obtained successfully` (Ctrl+C stops watching, not Caddy).

```bash
cd /opt/edge && docker compose up -d && docker compose logs -f caddy
```

Then from anywhere:

```bash
curl https://voicemitra-api.apoorvm.com/health/ready
```

**Sign-in.** Everything except the homepage's contact form and the sign-in itself needs a login. Make your staff
login from your PC (`.env` there points at Atlas); it prints a generated password once:

```bash
.venv/Scripts/python -m backend.create_staff <username>
```

Then sign in at `https://voicemitra.apoorvm.com/login` and set each patient's and family contact's login on the
patient's page ("Sign-in logins"). Check that strangers get nothing (both should say 401, and `/docs` 404):

```bash
curl -s -o /dev/null -w "%{http_code}
" https://voicemitra-api.apoorvm.com/api/patients
```
```bash
curl -s -o /dev/null -w "%{http_code}
" https://voicemitra-api.apoorvm.com/api/contact
```

## 9. Website on Vercel at voicemitra.apoorvm.com (any time; API calls work once step 8 is done)

1. <https://vercel.com> → sign in with GitHub → **Add New → Project** → import `Apoorv012/VoiceMitra`.
2. **Root Directory: `web`** (framework is detected as Next.js).
3. Environment variables (Production and Preview):
   - `BACKEND_URL` = `https://voicemitra-api.apoorvm.com`
   - `NEXT_PUBLIC_WS_ORIGIN` = `wss://voicemitra-api.apoorvm.com`

   The build fails on purpose if either is missing (`web/next.config.ts`). Set them even if the API host
   doesn't exist yet.
4. Deploy.
5. Domain: Vercel project → **Settings → Domains → Add** `voicemitra.apoorvm.com`. Vercel shows the DNS record it
   wants; add it in Cloudflare DNS (usually `CNAME voicemitra → cname.vercel-dns.com`, or the project-specific value
   Vercel shows) with the proxy **off** (grey cloud), so Vercel can issue the certificate.

Until the API is live (steps 2-8 above) the site already works as a website: the homepage loads, but log in, the screens and the
contact form can't reach the API (the form then shows the email address instead).

Vercel redeploys on every push that changes `web/`, and builds a preview for pull requests.

## 10. Phone apps (point them at the API host, never the website)

`mobile/android/gradle.properties` sets `voicemitra.serverUrl=https://voicemitra-api.apoorvm.com` (done
2026-11-11); build and send the APK (`mobile/android/README.md`). Patients sign in with the login staff set for them
on the website. Phones that already have the app pick up the new
address with the update, unless someone typed an address under Me → Advanced. Build updates on the same PC
each time: a sideloaded update has to be signed with the same key as the installed app.

iPhone: `defaultServer` in `mobile/ios/VoiceMitra/Sources/VoiceMitra/Store.swift` is the API host (2026-11-11);
rebuild and reinstall. A phone where someone typed another address keeps it (Me → Advanced).

Apps older than 2026-11-11 don't send their device token on every request, so against the locked-down API they
fail to load anything: update them.

---

## Day to day

- **Deploy:** push to `main`. Backend changes go to the server; `web/` changes go to Vercel.
- **A deploy restarts the API, which drops any call in progress.** Reminders and dose timers come back
  from the database. Avoid pushing backend changes while someone is on a call.
- **Logs:** `ssh -i "$KEY" "$SERVER" "cd /opt/voicemitra && docker compose logs -f --tail 100 api"`
- **Roll back:** re-run an older successful *Backend* run in the Actions tab (it redeploys that commit), or on
  the server: `cd /opt/voicemitra && IMAGE_TAG=$(docker image ls ghcr.io/apoorv012/voicemitra-api --format '{{.Tag}}' | tail -1) docker compose up -d`
  (the server keeps the current image and the one before). Images from before the move to Oracle are x86 and don't run there.
- **What uses the memory:** `docker stats` on the server.
- **Update Caddy:** `cd /opt/edge && docker compose pull && docker compose up -d` (all sites drop for a few seconds).
- **Change a setting:** edit `/opt/voicemitra/.env` on the server, then `docker compose up -d` there.
- **Dependencies:** the image installs `requirements.lock`, not `requirements.txt`. After changing
  `requirements.txt`, regenerate the lock (command at the top of `requirements.lock`).

## Adding another project to the server

1. The project gets its own folder `/opt/<project>` (`sudo install -d -o ubuntu -g ubuntu /opt/<project>`) with its own
   `docker-compose.yml` and `.env`. Its web-facing service joins the `edge` network under a unique alias, as in
   [`docker-compose.yml`](docker-compose.yml). It needs no published port; if its deploy wants one for a health check, use
   a free one on `127.0.0.1` (VoiceMitra has 8000). Its images must be built for `linux/arm64`.
2. Add `/opt/edge/conf/sites/<project>.caddy`, like [`voicemitra.caddy`](edge/conf/sites/voicemitra.caddy), and a DNS
   record as in step 7.
3. Check and load it. The other sites stay up:

```bash
cd /opt/edge && docker compose exec caddy caddy validate --config /etc/caddy/Caddyfile && docker compose exec caddy caddy reload --config /etc/caddy/Caddyfile
```

## Trying the image on your PC

The same image, against your local MongoDB, before pushing (Docker Desktop running; Git Bash):

```bash
docker build -t voicemitra-api:local .
```
```bash
docker run --rm --name vm-local --env-file .env -e "MONGODB_URI=mongodb://host.docker.internal:27017/?directConnection=true" -e FIREBASE_CREDENTIALS=/run/secrets/firebase.json -v "C:/path/to/<firebase key>.json:/run/secrets/firebase.json:ro" -p 127.0.0.1:18000:8000 voicemitra-api:local
```

`directConnection=true` is needed because the local MongoDB is a replica set that calls itself `127.0.0.1`,
which inside a container means the container itself. Atlas doesn't need it. To put the web app in front of
it the way Vercel does: in `web/`, `BACKEND_URL=http://127.0.0.1:18000 NEXT_PUBLIC_WS_ORIGIN=ws://127.0.0.1:18000
npx next build && npx next start -p 13000`. Afterwards delete `web/.next`: that build has the test address in
it, and `npm run dev` would otherwise reuse it.
