#!/usr/bin/env bash
# One-time setup of a fresh Ubuntu server (Oracle Cloud, ARM) that hosts several projects. Run it once after
# logging in over SSH (docs/deployment.md step 2):
#
#   sudo bash bootstrap-server.sh
#
# Installs Docker, adds swap, turns on security updates, and creates:
#   - /opt/edge        Caddy, the one front door for every project (deploy/edge/)
#   - /opt/voicemitra  this project
#   - "edge"           the Docker network on which Caddy reaches each project
# Safe to run again. It doesn't touch the firewall (iptables).
set -euo pipefail

if [[ $EUID -ne 0 ]]; then echo "run with sudo" >&2; exit 1; fi
LOGIN_USER="${SUDO_USER:-ubuntu}"

echo "== Docker"
if ! command -v docker >/dev/null; then
  apt-get update -y
  apt-get install -y ca-certificates curl
  install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
  chmod a+r /etc/apt/keyrings/docker.asc
  . /etc/os-release
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu ${VERSION_CODENAME} stable" \
    > /etc/apt/sources.list.d/docker.list
  apt-get update -y
  apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
fi
systemctl enable --now docker
usermod -aG docker "$LOGIN_USER"   # lets the deploy job run docker without sudo

echo "== Swap (2 GB)"
if ! grep -q /swapfile <<<"$(swapon --show)"; then
  fallocate -l 2G /swapfile
  chmod 600 /swapfile
  mkswap /swapfile
  swapon /swapfile
  grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

echo "== Time zone and clock"
# The app uses APP_TIMEZONE for dose times; the server clock just has to be right (timers depend on it).
timedatectl set-ntp true || true

echo "== Docker network 'edge'"
docker network inspect edge >/dev/null 2>&1 || docker network create edge >/dev/null

echo "== /opt/edge and /opt/voicemitra"
install -d -o "$LOGIN_USER" -g "$LOGIN_USER" -m 0755 /opt/edge
install -d -o "$LOGIN_USER" -g "$LOGIN_USER" -m 0750 /opt/voicemitra
install -d -o "$LOGIN_USER" -g "$LOGIN_USER" -m 0700 /opt/voicemitra/secrets

echo "== Automatic security updates"
apt-get install -y unattended-upgrades >/dev/null
dpkg-reconfigure -f noninteractive unattended-upgrades || true

echo
echo "Done. Log out and back in (so '$LOGIN_USER' is in the docker group), then go on with docs/deployment.md step 3."
