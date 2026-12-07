# Hosting the API on Oracle Cloud's free tier

The API (with its document worker) runs on an Oracle Cloud "Always Free"
server; the web app runs on Vercel's free plan. About 30 minutes the first
time.

```
Browser ──▶ Vercel (web app) ──/api/…──▶ Oracle server: Caddy (HTTPS) ──▶ AccessLayer API
                                                                         documents + database on its disk
```

## 1. Create the server

1. Sign up at [cloud.oracle.com](https://cloud.oracle.com). Choose your
   **home region** carefully: free servers can only be made there, and it
   can't be changed. Oracle asks for a card to check identity; Always Free
   resources are not charged.
2. **Compute → Instances → Create instance.**
   - **Image:** Canonical Ubuntu 24.04.
   - **Shape:** Ampere, `VM.Standard.A1.Flex`, **2 OCPUs and 12 GB memory**
     (the free allowance is 4 OCPUs and 24 GB in total).
   - **Networking:** create a new virtual cloud network with a public subnet,
     and keep "Assign a public IPv4 address" on.
   - **SSH keys:** upload your public key (`~/.ssh/id_ed25519.pub`; make one
     with `ssh-keygen -t ed25519` if you have none).
   - If it says **out of capacity**, try another availability domain, or
     again later: free Ampere servers are popular.
3. Note the server's **public IP address**, then check you can log in:
   `ssh ubuntu@<IP>`.

## 2. Open the web ports

The server needs ports 80 and 443 open for HTTPS. On the instance's page:
**Subnet → Security lists → Default security list → Add ingress rules**, and
add two rules, each with source CIDR `0.0.0.0/0`, protocol TCP, and
destination port `80` for one and `443` for the other.

(The server's own firewall is opened by the setup script.)

## 3. Install AccessLayer on it

From the repository on your computer:

```sh
deploy/oracle/push.sh ubuntu@<IP>
```

This copies the API's code (never your local documents) and runs
`setup.sh` on the server, which:

- installs Python packages, text recognition and [Caddy](https://caddyserver.com);
- runs the API as a service that starts on boot and restarts if it stops;
- serves it over HTTPS at `https://<ip-with-dashes>.sslip.io`, a free
  address that points to your server; Caddy gets and renews the certificate;
- writes the settings to `/etc/accesslayer/accesslayer.env`, with a new
  admin token and sign-up turned off.

It ends by printing the address and the admin token. Open
`https://<address>/health`: it should say `{"status":"ok"}`.

Have your own domain? Point an `A` record at the server's IP and pass the
domain: `deploy/oracle/push.sh ubuntu@<IP> api.example.org`.

## 4. Create your account

```sh
ssh -t ubuntu@<IP> sudo accesslayer-user create you@example.org
```

Sign-up from the website is off, so only accounts made this way exist. To let
anyone sign up, set `ACCESSLAYER_ALLOW_SIGNUP=true` in the settings file (see
below).

## 5. Put the web app on Vercel

1. In Vercel, **Add New → Project** and import the repository from GitHub,
   with **Root Directory** `apps/web`. (Or, without GitHub: run
   `npx vercel --prod` inside `apps/web` and answer its questions.)
2. Add the environment variable `API_URL` = `https://<address from step 3>`,
   with no slash at the end. It is read while the site is built, so redeploy
   after changing it.
3. Deploy, open the site, and sign in.

Then tell the API where the site is, so its front page links there:

```sh
ssh -t ubuntu@<IP> sudo nano /etc/accesslayer/accesslayer.env
#   ACCESSLAYER_WEB_URL=https://your-site.vercel.app
ssh -t ubuntu@<IP> sudo systemctl restart accesslayer
```

To use AI help, open **Settings** on the site, enter the admin token, then
your Anthropic API key.

## Updating

```sh
deploy/oracle/push.sh ubuntu@<IP>     # copies the new code, installs, restarts
```

Redeploy the web app on Vercel too when it changed.

## Backups

```sh
ssh -t ubuntu@<IP> sudo accesslayer/deploy/oracle/backup.sh
scp 'ubuntu@<IP>:/var/backups/accesslayer-*.tar.gz' .
```

Each archive has the database and every document (and the saved AI key, if
any), so keep it somewhere private. To back up every night, add
`0 3 * * * /home/ubuntu/accesslayer/deploy/oracle/backup.sh` with
`sudo crontab -e`. It keeps the last 7.

## Keeping it free

- Stay within the Always Free allowance (Ampere: 4 OCPUs and 24 GB in total;
  200 GB of block storage). The shape above uses half.
- Oracle may reclaim Always Free servers that sit nearly idle for a week.
  Upgrading the account to Pay As You Go stops that, and Always Free
  resources stay free; set a budget alert of a few dollars if you do. Check
  Oracle's current terms.

## When something is wrong

| Problem | Look at |
|---|---|
| The API doesn't start | `sudo journalctl -u accesslayer -n 100` |
| HTTPS doesn't answer | Step 2's ingress rules; `sudo journalctl -u caddy -n 100` |
| Settings changes | `sudo nano /etc/accesslayer/accesslayer.env`, then `sudo systemctl restart accesslayer` |
| Forgotten password | `sudo accesslayer-user password you@example.org` |
| Large uploads fail through Vercel | Try the same upload on the API directly. If only Vercel fails, host the web app elsewhere (for example, on this server too). |
