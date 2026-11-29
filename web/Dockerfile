# ---- Build: static bundle with Vite ----
FROM node:24-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
# Public URL of the API, baked into the bundle at build time (Vite).
ARG VITE_API_BASE_URL
ENV VITE_API_BASE_URL=${VITE_API_BASE_URL}
RUN npm run build

# ---- Runtime: unprivileged nginx serving the bundle ----
FROM nginxinc/nginx-unprivileged:1.31-alpine AS runtime
COPY nginx/ /etc/nginx/templates/
COPY --from=build /app/dist /usr/share/nginx/html
# Railway injects PORT; API_ORIGIN must match VITE_API_BASE_URL (used by the CSP).
ENV PORT=8080 \
    API_ORIGIN=http://localhost:8000
EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=3s --retries=5 \
    CMD wget -q --spider "http://127.0.0.1:${PORT}/" || exit 1
