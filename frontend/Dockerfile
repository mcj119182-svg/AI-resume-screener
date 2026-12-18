FROM node:22-alpine AS build
WORKDIR /workspace
ARG VITE_API_KEY=dev-api-key-change-me
ARG VITE_API_BASE_URL=
ENV VITE_API_KEY=$VITE_API_KEY VITE_API_BASE_URL=$VITE_API_BASE_URL
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build

FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /workspace/dist /usr/share/nginx/html
EXPOSE 80
HEALTHCHECK --interval=15s --timeout=3s --retries=5 CMD wget -q -O - http://127.0.0.1/healthz || exit 1
