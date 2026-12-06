FROM python:3.12-alpine
LABEL org.opencontainers.image.source="https://github.com/slowm0e/docker-update-check"
# bash + GNU date for the script, docker CLI + buildx for the registry lookups
RUN apk add --no-cache bash coreutils docker-cli docker-cli-buildx
WORKDIR /app
COPY docker-update-check.sh server.py ./
RUN chmod +x docker-update-check.sh
EXPOSE 8390
# Version comes from the GitHub release; self-built images show "dev"
ARG VERSION=dev
LABEL org.opencontainers.image.version=$VERSION
ENV APP_VERSION=$VERSION
CMD ["python", "-u", "server.py"]
