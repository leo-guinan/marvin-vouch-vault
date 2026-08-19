# SPX Trust Battery — deployment

Live target: `https://spx.buildinpublicuniversity.com` (arc-vps, `5.161.247.95`).

## Architecture
- `services/spx_battery.py` — FastAPI app: `/` (battery page), `/battery` (JSON),
  `/health`. Reads real on-chain Vouch accounts from the marvin-vouch-vault
  program; honest zeros until SPX is actually locked.
- Runs as `spx-battery.service` (uvicorn) on `127.0.0.1:8840`, proxied by nginx
  under the `spx.buildinpublicuniversity.com` server block.

## Deploy (arc-vps, as root)
```bash
# 1. app + venv
mkdir -p /opt/spx-battery
rsync -az services/spx_battery.py services/requirements.txt arc-vps:/opt/spx-battery/
ssh arc-vps 'cd /opt/spx-battery && python3 -m venv venv && ./venv/bin/pip install -r requirements.txt gunicorn'

# 2. env (copy example; no secrets)
scp deploy/spx-battery.env.example arc-vps:/opt/spx-battery/.env

# 3. systemd
scp deploy/spx-battery.service arc-vps:/etc/systemd/system/spx-battery.service
ssh arc-vps 'systemctl daemon-reload && systemctl enable --now spx-battery'

# 4. nginx
scp deploy/spx-buildinpublicuniversity.nginx.conf \
    arc-vps:/etc/nginx/sites-available/spx.buildinpublicuniversity.com
ssh arc-vps 'ln -sf /etc/nginx/sites-available/spx.buildinpublicuniversity.com \
    /etc/nginx/sites-enabled/ && nginx -t && systemctl reload nginx'

# 5. TLS (ONLY after the DNS record below resolves)
ssh arc-vps 'certbot --nginx -d spx.buildinpublicuniversity.com \
  --non-interactive --agree-tos -m leo@memeticsresearch.com'
```

## DNS (external — needs Cloudflare DNS:Edit; the local token is read-only)
Create an A record in Cloudflare for the `buildinpublicuniversity.com` zone:
- Type `A`, Name `spx`, IPv4 `5.161.247.95`, Proxy **DNS only** (grey cloud),
  TTL Auto.
This matches `io.buildinpublicuniversity.com` (resolves directly to arc-vps).
Verify before certbot: `dig +short spx.buildinpublicuniversity.com` returns
`5.161.247.95`.

## Verify
```bash
curl -fsS https://spx.buildinpublicuniversity.com/health
curl -fsS https://spx.buildinpublicuniversity.com/battery   # honest zeros until locked
curl -fsS https://spx.buildinpublicuniversity.com/ | grep "<title>"
```
