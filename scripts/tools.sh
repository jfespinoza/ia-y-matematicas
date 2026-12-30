#!/usr/bin/env bash
set -euo pipefail
dest="$(mktemp -d)"
cd "$dest"
curl --proto '=https' --proto-redir '=https' --retry 2 -fsSL https://github.com/quarto-dev/quarto-cli/releases/download/v1.11.9/quarto-1.11.9-linux-amd64.tar.gz -o q.tar.gz
echo "9d037baa3b38ffac7217edca1d2e53760b0fab4d5749220740a32056e03a1530  q.tar.gz" | sha256sum -c -
mkdir -p quarto playwright-core
tar -xzf q.tar.gz -C quarto --strip-components=1
curl --proto '=https' --proto-redir '=https' --retry 2 -fsSL https://registry.npmjs.org/playwright-core/-/playwright-core-1.62.1.tgz -o pw.tar.gz
echo "954be1e183d0ddb9748fe0d2d08b0b66a9210c74dd75c397aeb70303b9f08a00  pw.tar.gz" | sha256sum -c -
tar -xzf pw.tar.gz -C playwright-core --strip-components=1
echo "$dest/quarto/bin" >> "$GITHUB_PATH"
echo "NODE_PATH=$dest" >> "$GITHUB_ENV"
