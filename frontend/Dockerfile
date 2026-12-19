FROM node:22-alpine AS build
WORKDIR /workspace
ARG VITE_API_BASE_URL=
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build

FROM nginx:1.27-alpine
COPY --from=build /workspace/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/app.conf.template
COPY docker-entrypoint.sh /docker-entrypoint.d/99-inject-api-key.sh
RUN chmod +x /docker-entrypoint.d/99-inject-api-key.sh
EXPOSE 80
HEALTHCHECK --interval=15s --timeout=3s --retries=5 CMD wget -q -O - http://127.0.0.1/healthz || exit 1
