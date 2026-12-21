FROM node:24-bookworm-slim
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
ARG API_URL=http://api:8000
ENV API_URL=$API_URL
RUN npm run build
USER node
EXPOSE 3001
CMD ["npm","run","start","--","--hostname","0.0.0.0","--port","3001"]
