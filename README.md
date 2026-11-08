# docker-update-check

See which Docker containers have updates waiting — web UI, registry digest check without pulling anything, and a password-protected prune button.

![Docker](https://img.shields.io/badge/docker-run-2496ED?logo=docker&logoColor=white)
![Homer](https://img.shields.io/badge/Homer-dashboard-green)
![License](https://img.shields.io/badge/license-MIT-blue)

I made this for myself, to glance at update status from my phone via my Homer dashboard. Maybe it's useful for you too.

Works with any container, whether you start it with docker run or compose; the tool itself is set up the old school docker run way.

![docker-update-check screenshot](screenshot.png)

## Features

- Compares each container's image digest with the registry's — no pulling, read-only
- Shows status, version, creation date and age for every container
- Checks on startup, on page load if the result is over an hour old, and on **Refresh**
- Remembers the last result and shows when it was checked and how long it took
- Optional "Prune unused images" button, protected by a password
- Tiny — Alpine + Python standard library, no other dependencies

## Installation

**Clone and build**
```bash
git clone https://github.com/slowm0e/docker-update-check.git
cd docker-update-check
docker build -t docker-update-check .
```

**Run**
```bash
docker run -d \
    --name docker-update-check \
    --restart unless-stopped \
    -v /opt/docker-update-check:/data \
    -v /var/run/docker.sock:/var/run/docker.sock \
    -e 'PRUNE_PASSWORD=changeme' \
    -p 8390:8390 \
    docker-update-check
```

Keep the single quotes around the password so characters like `$`, `!` and spaces work.

**Visit**
```
http://<server-ip>:8390
```

## Settings

| Setting | Default | Meaning |
|---|---|---|
| `STALE_MINUTES` | `60` | Opening the page re-checks if the last check is older than this |
| `PRUNE_PASSWORD` | not set | Shows a "Prune unused images" button (`docker image prune -a -f`) that asks for this password |
| `ENABLE_PRUNE` | `false` | Set to `true` to show the prune button without a password |
| `DATA_DIR` | `/data` | Where the last result is saved inside the container |
| `PORT` | `8390` | Port inside the container (to use another port, just change the left side of `-p`, e.g. `-p 9123:8390`) |

## Homer

Add a tile to Homer's `config.yml`:
```yaml
- name: "docker-update-check"
  subtitle: "Container updates"
  icon: "fab fa-docker"
  url: "http://<server-ip>:8390"
  target: "_blank"
```

## Updating

```bash
cd docker-update-check
git pull
docker build -t docker-update-check .
docker rm -f docker-update-check
# then the docker run command above
```

## Notes

- Mounting the Docker socket gives the container full control of Docker (root-equivalent). Keep port 8390 on your LAN only — don't forward it to the internet
- This container shows up in its own list as "Locally built", since it isn't from a registry. That's expected
- "Up to date" means no newer image exists, not that the image is maintained. An abandoned image will show as up to date forever, so check the Created/Version columns for anything suspiciously old
- The last result is saved in `/opt/docker-update-check/last-check.json`, so the page shows the previous result while a new check runs after a restart. Without that volume it still works, just from memory
- Private registries: also mount your login, e.g. `-v /root/.docker/config.json:/root/.docker/config.json:ro`

## License

MIT — use it, change it, share it; just keep the copyright notice from `LICENSE`.
