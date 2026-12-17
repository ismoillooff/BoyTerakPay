#!/usr/bin/env bash
#
# api.boyterak.myweb.uz ni ishga tushirish.
#
# OLDINDAN: Cloudflare DNS'da `api.boyterak` yozuvining bulutini KULRANG
# (DNS only) qiling. Sabab: Cloudflare Universal SSL `*.myweb.uz` faqat bir
# darajani qoplaydi, `api.boyterak` esa ikki daraja — proxy ostida TLS
# handshake uziladi. Sertifikat allaqachon origin'da mavjud.
#
# Tekshirish:  dig +short api.boyterak.myweb.uz  ->  188.245.121.141
#
set -euo pipefail

ROOT=/root/MiniAppTelegram/BoyTerakProect/BoyTerakPay
API_HOST=api.boyterak.myweb.uz

echo "==> DNS tekshiruvi"
IPS=$(dig +short "$API_HOST" A | tr '\n' ' ')
echo "    $API_HOST -> $IPS"
if ! echo "$IPS" | grep -q '188.245.121.141'; then
  echo "    XATO: yozuv hali Cloudflare proxy ostida (kulrang bulut qilinmagan)."
  echo "    Cloudflare -> DNS -> api.boyterak -> Proxy status: DNS only"
  exit 1
fi

echo "==> Sertifikat"
certbot certonly --webroot -w /var/www/boyterakpay-acme \
  -d "$API_HOST" --cert-name "$API_HOST" \
  --non-interactive --agree-tos --register-unsafely-without-email \
  --keep-until-expiring

echo "==> Frontendlarni API domeniga o'tkazamiz"
# `.env.production.local` vaqtincha same-origin qiymatni ushlab turadi.
# Uni o'chirish `.env.production` dagi haqiqiy API domenini faollashtiradi.
rm -f "$ROOT/FrontBoyTerakPay/admin/.env.production.local"
rm -f "$ROOT/FrontBoyTerakPay/miniapp/.env.production.local"

(cd "$ROOT/FrontBoyTerakPay/admin" && npm run build)
(cd "$ROOT/FrontBoyTerakPay/miniapp" && npm run build)

echo "==> nginx"
nginx -t
systemctl reload nginx

echo "==> Backend"
systemctl restart boyterakpay-api

echo "==> Tekshiruv"
curl -sS -o /dev/null -w "    front  : HTTP %{http_code}\n" https://boyterak.myweb.uz/
curl -sS -o /dev/null -w "    miniapp: HTTP %{http_code}\n" https://boyterak.myweb.uz/app/
curl -sS -o /dev/null -w "    api    : HTTP %{http_code}\n" https://$API_HOST/api/v1/health/

echo
echo "Tayyor. Endi boyterak.myweb.uz dagi /api/ blokini olib tashlash mumkin"
echo "(ixtiyoriy — u zarar qilmaydi, lekin ikkita yo'l qoladi)."
