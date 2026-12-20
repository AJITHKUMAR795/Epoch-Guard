FROM node:22-alpine AS builder

WORKDIR /app

RUN corepack enable

COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile

COPY . .

ARG VITE_API_BASE_URL=
ARG VITE_EPOCHGUARD_API_KEY=eg_demo_key_2026
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL
ENV VITE_EPOCHGUARD_API_KEY=$VITE_EPOCHGUARD_API_KEY

RUN pnpm run build

FROM nginx:1.27-alpine

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=builder /app/dist /usr/share/nginx/html

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
