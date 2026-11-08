# docker-update-check

Read-only Docker Update Check, for old school docker runs, served as a web page on port 8390.
Checks on startup, when you open the page, and when you click **Refresh**.

![docker-update-check screenshot](screenshot.png)

## Features

- Compares each container's image digest with the registry's, without pulling anything
- Shows status, version, creation date and age for every container
- Checks on startup, on page load if the result is over an hour old, and on Refresh
- Optional "Prune unused images" button, protected by a password
- Tiny: Alpine + Python standard library, no other dependencies

## Build

```bash
git clone https://github.com/slowm0e/docker-update-check.git
cd docker-update-check
docker build -t docker-update-check .
```

## Run

```bash
# Web UI on port 8390
docker run -d \
    --name docker-update-check \
    --restart unless-stopped \
    -v /opt/docker-update-check:/data \
    -v /var/run/docker.sock:/var/run/docker.sock \
    -e 'PRUNE_PASSWORD=changeme' \
    -p 8390:8390 \
    docker-update-check
```

Open `http://server:8390`.

Keep the single quotes around the password so characters like `$`, `!` and spaces work.

| Setting | Default | Meaning |
|---|---|---|
| `STALE_MINUTES` | `60` | Opening the page re-checks if the last check is older than this |
| `PRUNE_PASSWORD` | not set | Shows a "Prune unused images" button (`docker image prune -a -f`) that asks for this password |
| `ENABLE_PRUNE` | `false` | Set to `true` to show the prune button without a password |
| `DATA_DIR` | `/data` | Where the last result is saved inside the container |
| `PORT` | `8390` | Port inside the container (to use another port, just change the left side of `-p`, e.g. `-p 9123:8390`) |

## Updating

```bash
git pull
docker build -t docker-update-check .
docker rm -f docker-update-check
# then the docker run command above
```

## Notes

- Mounting the Docker socket gives the container full control of Docker (root-equivalent). Keep port 8390 on your LAN only; don't forward it to the internet.
- This container shows up in its own list as "Locally built", since it isn't from a registry. That's expected.
- "Up to date" means no newer image exists, not that the image is maintained. An abandoned image will show as up to date forever, so check the Created/Version columns for anything suspiciously old.
- The last result is saved in `/opt/docker-update-check/last-check.json`, so the page shows the previous result while a new check runs after a restart. Without that volume it still works, just from memory.
- Private registries: also mount your login, e.g. `-v /root/.docker/config.json:/root/.docker/config.json:ro`.

## License

MIT. Use it, change it, share it; just keep the copyright notice from `LICENSE`.
