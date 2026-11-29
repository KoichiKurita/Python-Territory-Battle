# syntax=docker/dockerfile:1

# ---- クライアントのビルド ----
FROM node:24-alpine AS build
WORKDIR /client
COPY client/package.json client/package-lock.json ./
RUN npm ci
COPY client/ ./
RUN npm run build

# ---- Caddy（HTTPSの自動化・静的ファイル配信・リバースプロキシ）----
FROM caddy:2-alpine
COPY deploy/Caddyfile /etc/caddy/Caddyfile
COPY --from=build /client/dist /srv
