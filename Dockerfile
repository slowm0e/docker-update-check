FROM python:3.12-alpine
# bash + GNU date for the script, docker CLI + buildx for the registry lookups
RUN apk add --no-cache bash coreutils docker-cli docker-cli-buildx
WORKDIR /app
COPY docker-update-check.sh server.py ./
RUN chmod +x docker-update-check.sh
EXPOSE 8390
CMD ["python", "-u", "server.py"]
