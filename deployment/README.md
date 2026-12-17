# Wdrozenie News Intelligence na serwerze WordPress

## 1. Wymagania serwera

- Linux VPS z Dockerem i Docker Compose
- WordPress w Apache lub Nginx
- domena i certyfikat HTTPS
- klucze API: NewsAPI, Google Gemini i Event Registry

Aplikacja Flask nie uruchomi się bezpośrednio jako zwykły moduł WordPress. Poniższa konfiguracja uruchamia ją jako osobny kontener i udostępnia na stronie WordPress.

## 2. Wgraj aplikację

Wgraj całą zawartość paczki poza folderem plugin-wordpress na serwer, np. do:

`/var/www/news-intelligence`

Skopiuj konfigurację kluczy:

```bash
cp deployment/.env.example .env
nano .env
```

Uzupełnij wszystkie trzy wartości i ustaw uprawnienia:

```bash
chmod 600 .env
docker compose -f deployment/docker-compose.yml up -d --build
docker compose -f deployment/docker-compose.yml ps
curl http://127.0.0.1:5000/health
```

Kontener nasłuchuje wyłącznie na localhost serwera.

## 3. Nginx i WordPress

Dodaj zawartość `deployment/nginx-location.conf` do aktywnego bloku `server` domeny WordPress, a następnie:

```bash
sudo nginx -t
sudo systemctl reload nginx
```

Otwórz `https://twoja-domena.pl/news-intelligence/`.

## 4. Apache

Dla Apache dodaj do VirtualHost domeny:

```apache
ProxyPreserveHost On
ProxyPass "/news-intelligence/" "http://127.0.0.1:5000/"
ProxyPassReverse "/news-intelligence/" "http://127.0.0.1:5000/"
```

Włącz wymagane moduły i przeładuj Apache:

```bash
sudo a2enmod proxy proxy_http
sudo systemctl reload apache2
```

## 5. Wtyczka WordPress

Spakuj folder `plugin-wordpress/news-intelligence` jako ZIP lub użyj gotowego `news-intelligence-wordpress.zip`.

W WordPress:

1. Wtyczki -> Dodaj nową -> Wyślij wtyczkę.
2. Zainstaluj i włącz wtyczkę.
3. Ustawienia -> News Intelligence.
4. Podaj adres `https://twoja-domena.pl/news-intelligence/`.
5. Utwórz stronę i wpisz shortcode `[news_intelligence]`.

Wtyczka wyświetla aplikację w ramce iframe. WordPress nie wykonuje kodu Python ani nie ujawnia kluczy API.

## Aktualizacja

```bash
docker compose -f deployment/docker-compose.yml up -d --build
docker compose -f deployment/docker-compose.yml logs --tail=100
```
