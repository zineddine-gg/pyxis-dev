FROM node:22-alpine

WORKDIR /app

COPY package.json package-lock.json ./

RUN npm ci

COPY . .

EXPOSE 5185

# Port fixé dans vite.config.ts (5185), exposé ici pour rester aligné avec docker-compose.
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0", "--port", "5185", "--strictPort"]
