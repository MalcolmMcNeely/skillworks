FROM node:22-bookworm-slim AS claude-code
# One exact version: this file is an input of the check, so a new version here runs the tests again.
RUN npm install --global @anthropic-ai/claude-code@2.1.350

# The script tests run here because on Windows every git and bash process they start is slow to start.
FROM python:3.13-slim-bookworm

COPY --from=ghcr.io/astral-sh/uv:0.8 /uv /uvx /usr/local/bin/
COPY --from=node:22-bookworm-slim /usr/local/bin/node /usr/local/bin/node
COPY --from=claude-code /usr/local/bin/claude /usr/local/bin/claude
RUN claude --version

RUN apt-get update \
    && apt-get install --yes --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

# Fetched once at build, so a run does not download pytest into every fresh container.
RUN uv run --no-project --with pytest --with pytest-xdist --with filelock python -c ""
# The Blind clone's build takes git-filter-repo from uvx, at the version the harness names.
RUN uvx git-filter-repo==2.47.0 --version

WORKDIR /repo
