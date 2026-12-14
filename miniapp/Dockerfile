FROM node:24-bookworm-slim AS build
WORKDIR /app/miniapp
COPY miniapp/package.json miniapp/package-lock.json ./
RUN --mount=type=cache,target=/root/.npm npm ci --prefer-offline --no-audit --no-fund
ENV NEXT_TELEMETRY_DISABLED=1 BUILD_STANDALONE=1
COPY src/mirea_career/contracts/*.json /app/src/mirea_career/contracts/
COPY miniapp/ ./
RUN npm run build

FROM node:24-bookworm-slim
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1 NODE_ENV=production HOSTNAME=0.0.0.0 PORT=3000
COPY --from=build /app/miniapp/.next/standalone/ ./
COPY --from=build /app/miniapp/.next/static/ ./miniapp/.next/static/
COPY --from=build /app/miniapp/public/ ./miniapp/public/
USER node
CMD ["node", "miniapp/server.js"]
