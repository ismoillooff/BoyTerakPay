# PHASE 0 — Repository va muhit auditi

Sana: 2026-08-31 · Auditor: platforma jamoasi

## 1. Repository holati

| Tekshiruv | Natija |
|---|---|
| Repository bo'shmi | **Ha** — bironta fayl yo'q edi |
| `.git` mavjudmi | **Yo'q** edi (ushbu ish doirasida `git init` qilindi) |
| Mavjud backend | Yo'q |
| Mavjud frontend | Yo'q |
| Mavjud Telegram kodi | Yo'q |
| Mavjud auth | Yo'q |
| Migratsiyalar | Yo'q |
| Package manager | Yo'q (npm mavjud, pnpm/yarn yo'q) |
| **Repositoryda real sir topildimi** | **Yo'q** — repository bo'sh edi |

> Xulosa: greenfield loyiha. Merosdan kelib chiqadigan cheklov yo'q,
> shuning uchun barcha arxitektura qarorlari erkin qabul qilindi.

## 2. Muhit

| Komponent | Holat |
|---|---|
| Python | 3.12.3 ✅ (`venv` moduli bor) |
| Node / npm | 22.23.1 / 10.9.8 ✅ |
| PostgreSQL 16.15 | ishlayapti (`127.0.0.1:5432`) — **lekin ishlatilmaydi**, qarang ADR-0003 |
| **Redis** | ❌ o'rnatilmagan — **ishlatilmaydi** (ADR-0004) |
| **Docker** | ❌ o'rnatilmagan — **ishlatilmaydi** (ADR-0005) |
| nginx | 1.24.0 ✅ (48 ta sayt, systemd bilan) |

### Band portlar (mashina umumiy)

```
8000 8002 8011 8012 8021 8031 8041 8052 8061 8071 8091 8098 8099 8101 8111
3081 3101 3102 3111
```

### Ushbu loyihaga ajratilgan portlar

| Xizmat | Port |
|---|---|
| Backend (Django) | **8002** |
| Mini App (dev) | **3120** |
| Admin (dev) | **3121** |
| Bot | port egallamaydi (polling) |

## 3. Mashinadagi foydali referenslar

`/root/Project/LegalProtection.uz/Backend/apps/payments/providers/` ichida
**jonli Click va Payme integratsiyasi** hamda reconciliation buyrug'i mavjud.
PHASE 12 da provayder abstraksiyasi shu ishlaydigan integratsiyaga
tayanadi (nusxa ko'chirilmaydi — interfeys shakli referens sifatida olinadi).

## 4. Xavfsizlik kuzatuvi

Ushbu bosqichda bitta sir qabul qilindi: Telegram bot tokeni
(**@BoyterakPayBot**, id `8874672424`).

Ko'rilgan choralar:

1. Token faqat `BackendBoyTerakPay/.env` va `BotBoyTerakPay/.env` ichida;
2. Ikkala fayl ham `chmod 600`;
3. `.gitignore` `.env` ni bloklaydi (`git check-ignore` bilan tasdiqlangan);
4. `.env.example` da qiymat **bo'sh**;
5. Kodda `SecretStr` — tasodifiy `print()`/`repr()` tokenni ochmaydi;
6. Bot loglarida `RedactTokenFilter` tokenni matndan olib tashlaydi;
7. Token frontend bundle'ga umuman kirmaydi (frontend uni bilmaydi).

> ⚠️ **Tavsiya**: token suhbat matnida ochiq uzatildi, ya'ni u yozishmalar
> tarixida qoladi. Productionga chiqishdan oldin BotFather orqali
> `/revoke` qilib **rotate qilish** kerak. Rotatsiya faqat ikkita `.env`
> faylini yangilashni talab qiladi.
