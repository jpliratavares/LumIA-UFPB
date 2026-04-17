FROM node:20-alpine

WORKDIR /apps/web

COPY apps/web/package*.json ./
RUN npm ci

COPY apps/web ./

EXPOSE 8080

CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]
