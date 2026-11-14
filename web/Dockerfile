# Development server. A production build served as static files comes with M8.
FROM node:22-slim

RUN npm install --global pnpm@10.28.0

WORKDIR /app
COPY package.json pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile

COPY . .
EXPOSE 5173
CMD ["pnpm", "dev", "--host", "0.0.0.0"]
