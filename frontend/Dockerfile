FROM node:24-slim

WORKDIR /app

# 依存だけ先に入れてレイヤキャッシュを効かせる（lockfile で再現性を担保）
COPY package.json package-lock.json ./
RUN npm ci

COPY . .

EXPOSE 5173
CMD ["npm", "run", "dev"]
