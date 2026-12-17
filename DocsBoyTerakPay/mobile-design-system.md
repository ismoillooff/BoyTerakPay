# BoyTerakPay — Mobile Design System

Telegram Mini App uchun **native mobil ilova** darajasidagi dizayn tizimi.
React + TypeScript + Tailwind 4 stack o'zgarmaydi; o'zgaradigan narsa —
vizual til va o'zaro ta'sir naqshlari.

Asosiy tuval: **390 × 844**. Qo'llab-quvvatlanadigan kenglik: 320–430.

---

## 1. Audit natijasi (redizayngacha)

Real brauzerda (Chrome headless, 390×844, seed ma'lumot bilan) olingan
skrinshotlar asosida.

| # | Muammo | Qayerda | Ta'siri |
|---|---|---|---|
| A1 | **Emoji ikonlar** — pastki navigatsiya, sarlavha, tezkor amallar, bo'sh holatlar (~150 ta) | hamma joyda | Ilova o'yinchoqdek ko'rinadi; platformalar aro turlicha chiziladi |
| A2 | **Tezkor amallar birinchi ekranga sig'maydi** — Home 1946px, ko'rinadigan qism 844px | Collector Home | QR/Naqd/Qarzdorlar 1 bosishda emas (§84 buzilgan) |
| A3 | **Har narsa oq karta** — karta ichida karta, karta ichida tugma | Collector/Seller Home | Ierarxiya yo'q; sahifa uzayadi |
| A4 | **6 ta bir xil katta karta** tezkor amallar sifatida | Seller Home | §21/§88 to'g'ridan-to'g'ri taqiqlaydi |
| A5 | **Asosiy amal ikkilamchi ko'rinadi** — «To'lash» shaffof, «Naqd berdim» to'q | Seller Home | Eng muhim tugma yo'qoladi |
| A6 | **Kontent pastki navigatsiya ostida qoladi** | Cashbox bo'sh holati | Matn kesilib qoladi (§14 buzilgan) |
| A7 | **Ikki qator filtr chip** + katta qidiruv = ro'yxatgacha ~140px | Shops | Ekranda 2.5 ta karta |
| A8 | **Holat ikki marta** — pill + karta ichidagi qator | Shop kartasi | Shovqin |
| A9 | **Sarlavhada brend nomi** va ostida salomlashish — ikki qator behuda | Home | Birinchi ekran qisqaradi |
| A10 | **Rang Telegram mavzusidan** olinadi | global | Har qurilmada boshqa ilovadek; BoyTerak identifikatori yo'q |
| A11 | **Bo'sh holat ekran o'rtasida osilib qoladi**, ustida 350px bo'shliq | Cashbox | «Buzilgan» taassurot |
| A12 | Tipografika shkalasi yo'q — har ekranda o'z o'lchami | hamma joyda | Yagona til yo'q |

Saqlanadigan kuchli tomonlar: 5 ta pastki tab allaqachon bor · xavfsiz zona
hisoblangan · skeleton/empty/error komponentlari mavjud · `Money`
komponenti tiyin→so'm ni to'g'ri formatlaydi · haptik chaqiruvlar bor.

---

## 2. Dizayn yo'nalishi

> **Sokin, ishonchli, tez.** Bozorda, quyosh ostida, bir qo'lda
> ishlatiladigan moliyaviy ilova.

* bitta kuchli aksent rang, qolgani neytral;
* rang **faqat ma'no uchun** — bezak uchun emas;
* bitta ekranda **bitta** asosiy harakat;
* karta — istisno, ro'yxat — qoida;
* raqam matndan ustun: pul har doim eng katta element;
* animatsiya sezilmaydi, lekin bor.

Qochiladi: gradient devorlari, shisha effekt, neon, o'yin uslubi, har
blokka soya, 30px radiusli «o'yinchoq» kartalar, desktop sarlavhalar.

---

## 3. Rang tizimi

Aksent **mavjud brend rangidan** olingan (`admin/src/styles/index.css` →
`--color-brand: #2450e6`). Yangi palitra o'ylab topilmadi.

### Neytral

| Token | Qiymat | Ishlatilishi |
|---|---|---|
| `--c-bg` | `#f5f6f8` | Ekran foni |
| `--c-surface` | `#ffffff` | Karta, ro'yxat, sarlavha |
| `--c-surface-2` | `#eef0f4` | Input, chip, ikkilamchi yuza |
| `--c-text` | `#0d1220` | Asosiy matn, raqam |
| `--c-text-2` | `#5b6472` | Yorliq, ikkilamchi matn |
| `--c-text-3` | `#8b94a3` | Izoh, sana, joy egallovchi |
| `--c-line` | `#e3e6ec` | Chegara |
| `--c-line-soft` | `#eef0f4` | Ro'yxat ichidagi ajratgich |

### Brend

| Token | Qiymat |
|---|---|
| `--c-primary` | `#2450e6` |
| `--c-primary-press` | `#1c40c4` |
| `--c-primary-soft` | `#e8edfd` |
| `--c-on-primary` | `#ffffff` |

### Semantik — ma'nosi hech qachon o'zgarmaydi

| Holat | Asosiy | Yumshoq | Ma'nosi |
|---|---|---|---|
| success | `#0d9488` | `#e0f2f0` | To'langan, tasdiqlangan |
| warning | `#d97706` | `#fdf0dd` | Qisman, e'tibor |
| danger | `#dc2626` | `#fce9e9` | Qarzdor, xato, nizo |
| pending | `#4f46e5` | `#eceafc` | Kutilmoqda |
| neutral | `#5b6472` | `#eef0f4` | Ma'nosiz holat |

**Qoida:** holat hech qachon faqat rang bilan ifodalanmaydi — har doim
belgi (ikon/nuqta) yoki matn hamroh bo'ladi (§73).

### Telegram mavzusi

Aksent va semantik ranglar Telegram mavzusidan **olinmaydi** — aks holda
ilova har qurilmada boshqacha ko'rinadi va «to'langan» yashilligi
yo'qoladi. Telegram mavzusidan faqat ixtiyoriy fon moslashuvi olinadi.

---

## 4. Tipografika

Tizim shrifti (`-apple-system` / `Roboto`) — yuklanmaydi, darhol chiziladi.

| Rol | O'lcham / balandlik | Og'irlik | Izoh |
|---|---|---|---|
| `money-hero` | 30/34 | 700 | Hero summasi. 320px da 26px ga tushadi |
| `money-lg` | 22/26 | 700 | Ekran boshidagi summa |
| `money-md` | 17/22 | 650 | Ro'yxat qatoridagi summa |
| `title-page` | 17/22 | 700 | Sarlavha |
| `title-section` | 13/16 | 700 | Bo'lim sarlavhasi, `letter-spacing: .04em`, CAPS |
| `title-row` | 15/20 | 600 | Ro'yxat qatori nomi |
| `body` | 15/20 | 400 | Asosiy matn |
| `secondary` | 13/18 | 400 | Ikkilamchi |
| `caption` | 11/14 | 500 | Sana, meta |
| `button` | 15/20 | 650 | Tugma matni |
| `tab` | 10/12 | 600 | Tab yorlig'i |

Barcha raqamlarda `font-variant-numeric: tabular-nums` — ustunlar
siljimaydi.

Pul **hech qachon** 34px dan katta emas: `9 999 999 999 so'm` 320px
ekranga sig'ishi shart (§97).

---

## 5. Masofa, radius, soya

Masofa shkalasi: **4 · 8 · 12 · 16 · 20 · 24 · 32**.
Ekran chetidan gorizontal otступ — **16px** (320px da ham).

| Radius | Qiymat | Qayerda |
|---|---|---|
| `--r-sm` | 8px | Chip, badge |
| `--r-md` | 12px | Input, kichik tugma |
| `--r-lg` | 16px | Karta, ro'yxat bloki, tugma |
| `--r-xl` | 20px | Hero, bottom sheet |
| `--r-full` | 999px | Avatar, dumaloq tugma |

Soya **faqat ikki joyda**: suzuvchi pastki panel va bottom sheet.
Kartalar soya emas, **chegara** (`--c-line`) bilan ajratiladi — bu
ekranni tinch qiladi va past kontrastli displeyda aniqroq.

---

## 6. Ikonlar

**Emoji butunlay olib tashlanadi.** O'rniga bitta ichki SVG to'plami:

* `stroke-width: 1.75`, `stroke-linecap: round`, `stroke-linejoin: round`;
* `currentColor` — rang kontekstdan keladi;
* nominal o'lcham 24px (tab), 20px (ro'yxat), 18px (inline);
* `viewBox="0 0 24 24"`, piksel setkasiga tekislangan.

Kutubxona **qo'shilmaydi** (§74): kerakli ~30 ta ikon qo'lda yoziladi,
bu bundle'ga ~4 KB qo'shadi (lucide-react ~50 KB+ bo'lardi).

---

## 7. Navigatsiya

### Pastki tab paneli

Aynan **5 ta** tab. Balandlik 56px + xavfsiz zona. Tegish maydoni ≥ 48px.

| Collector | Seller |
|---|---|
| Bosh · Sotuvchilar · Yig'im · Kassa · Profil | Bosh · To'lovlar · Joyim · Murojaat · Profil |

Faol holat: ikon **to'ldirilgan** variant + aksent rang + yorliq
og'irligi 700. Rang yagona farqlovchi emas (§73).
Badge: 16px doira, `--c-danger`, `9+` chegarasi.

### Sarlavha

* **Bosh ekranda** sarlavha yo'q — uning o'rniga salomlashish + kontekst
  (sektor / savdo joyi) va ikkita dumaloq amal (bildirishnoma, profil).
  Bu A9 ni hal qiladi va birinchi ekranda ~56px yutadi.
* **Ichki ekranda**: `[←]  Sarlavha  [amal]`, balandlik 52px, yopishqoq.
* Telegram BackButton bilan birga ishlaydi (§69, §78).

---

## 8. Sirt naqshlari

| Naqsh | Qachon | Ko'rinishi |
|---|---|---|
| **Hero** | Ekranning bitta asosiy moliyaviy faktı | Aksent fon, oq matn, radius `xl`, ichida **karta yo'q** |
| **Metric strip** | Hero ostidagi 3 ta raqam | Chegarasiz, ajratgich chiziqlari bilan, bosiladigan |
| **NativeList** | Har qanday navigatsiya yoki kalit-qiymat ro'yxati | Oq blok, ichida `1px` ajratgich, chevron |
| **Row card** | Ro'yxatdagi biznes obyekti (savdo joyi, to'lov) | Chegarali oq blok, chapda 3px holat chizig'i |
| **Section** | Guruh sarlavhasi | CAPS `title-section`, ustida 24px, ostida 8px |
| **Sticky action** | Ekranning asosiy amali | Pastda, fon blur, xavfsiz zona hisobga olingan |

**Karta ichida karta taqiqlanadi.** Hero ichidagi raqamlar ajratgich
bilan bo'linadi, ichki karta bilan emas.

---

## 9. Tugmalar

Faqat **to'rt** variant (§62):

| Variant | Balandlik | Ko'rinishi |
|---|---|---|
| `primary` | 52 | To'q aksent, oq matn, radius `lg` |
| `secondary` | 52 | `surface-2` fon, to'q matn |
| `ghost` | 44 | Fon yo'q, aksent matn |
| `danger` | 52 | `danger-soft` fon, `danger` matn |

Holatlar: `default · pressed (scale .98 + to'qroq) · disabled (.45 opacity)
· loading (spinner + matn qoladi)`.
Bosilganda `active:scale-[0.98]` va `transition 120ms`.

---

## 10. Bottom sheet

Kritik amallar **faqat** sheet orqali (§63): to'lov summasi, provayder
tanlash, naqd tasdiqlash, topshirish, filtr, kun tafsiloti.

* yuqori burchaklar `--r-xl`, drag handle 36×4px;
* backdrop `rgba(9,13,20,.45)`, bosilganda yopiladi;
* `max-height: 88dvh`, ichki scroll faqat kerak bo'lganda;
* pastki отступ `env(safe-area-inset-bottom)`;
* klaviatura ochilganda CTA ko'rinib turadi (`dvh` + `interactive-widget`);
* animatsiya 220ms `cubic-bezier(.32,.72,0,1)`, `prefers-reduced-motion` da yo'q.

---

## 11. Holatlar

| Holat | Qoida |
|---|---|
| Loading | Skeleton **yakuniy kontentga o'xshaydi** — layout sakramaydi |
| Empty | Ikon (SVG) + sarlavha + bir jumla + (agar bor bo'lsa) amal. **Ekran o'rtasida emas, kontent oqimida** |
| Error | Sabab + «Qayta urinish». Xom JSON yoki stack ko'rsatilmaydi |
| Moliyaviy amal | So'rov ketayotganda tugma `disabled` + spinner; muvaffaqiyat **faqat backend javobidan** |

---

## 12. Harakat va haptika

150–220ms, `ease-out`. Sahifa o'tishi — 160ms opacity+2px siljish.
Bosish — `scale(.98)`. `prefers-reduced-motion: reduce` da hammasi o'chadi.

Haptika **faqat to'rt hodisada**: to'lov muvaffaqiyatli · naqd qabul
qilindi · topshirish yaratildi · tab almashtirildi (light). Har bosishda
tebranish yo'q (§68).

---

## 13. Moliyaviy chegara (o'zgarmaydi)

Redizayn **hech qanday** moliyaviy mantiqqa tegmaydi:

* summa backenddan keladi, frontend faqat formatlaydi (tiyin → so'm);
* `PAID` holati faqat backend javobidan;
* `tenant_id` / `collector_id` / rol frontenddan yuborilmaydi;
* float arifmetika yo'q.

---

## 14. Ekran spetsifikatsiyasi

### Collector · Bosh
```
[salomlashish + sektor ▾]        [🔔] [avatar]
┌─ HERO ──────────────────────────────────┐
│ BUGUNGI YIG'IM                          │
│ 6 250 000 so'm                          │
│ ▓▓▓▓▓▓▓░░░ 73%                          │
│ Reja 8 500 000  ·  Qoldi 2 250 000      │
└─────────────────────────────────────────┘
[ 87 To'ladi | 33 Qarzdor | 3 Kutilmoqda ]   ← bosiladigan strip
[ QR ] [ Naqd ] [ Qarzdorlar ] [ Tasdiqlar ] ← 4 ta tezkor amal
Qo'limdagi naqd  2 150 000 so'm   Topshirish →
Marshrut 87/120  ▓▓▓▓▓▓░░  Davom ettirish →
So'nggi yig'imlar (ro'yxat)
```
Birinchi ekran (844px) chegarasi: **tezkor amallar qatoridan keyin**.

### Seller · Bosh
```
[salomlashish + A-024 ▾]         [🔔] [avatar]
┌─ HERO ──────────────────────────────────┐
│ BUGUNGI TO'LOV                          │
│ 50 000 so'm                             │
│ ● To'lanmagan                           │
│ [      TO'LASH      ]  ← primary, to'liq │
│ [    Naqd berdim    ]  ← secondary       │
└─────────────────────────────────────────┘
[ Bugun | Eski qarz | Jami | Avans ]  ← metric strip
[ Kalendar ] [ Cheklar ] [ Qarz ] [ Murojaat ]
Oxirgi to'lov (qator)             Barchasi →
```

Qolgan ekranlar shu naqshlardan yig'iladi: sarlavha → (hero yoki
segmented) → ro'yxat → sticky amal.

---

## 15. Qabul mezoni

- [ ] Bitta ham emoji UI ikoni sifatida ishlatilmaydi
- [ ] Collector Home: QR/Naqd/Qarzdorlar/Tasdiqlar 844px ichida
- [ ] Seller Home: TO'LASH va Naqd berdim 844px ichida
- [ ] 320–430px: gorizontal siljish yo'q
- [ ] Kontent hech qayerda pastki panel ostida qolmaydi
- [ ] Karta ichida karta yo'q
- [ ] Tegish maydoni ≥ 44px
- [ ] Holat rangdan tashqari belgi bilan ham ifodalanadi
- [ ] `prefers-reduced-motion` hurmat qilinadi
- [ ] Build toza, backend testlari yashil
