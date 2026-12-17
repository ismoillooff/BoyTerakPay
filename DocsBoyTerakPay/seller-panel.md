# Sotuvchi kabineti (Seller Mini App)

Sotuvchi ilovani kuniga bir marta, bir necha soniyaga ochadi. Shu vaqt
ichida u uchta savolga javob topishi kerak:

1. Bugun qancha to'lashim kerak?
2. Jami qarzim qancha?
3. Qanday to'layman?

Shu sabab bosh sahifaning eng tepasida summa va **ikkita to'lov usuli**
turadi; qolgan hamma narsa pastda.

---

## Pastki navigatsiya — 5 ta bo'lim

```
🏠 Bosh        moliyaviy holat va tezkor amallar
💳 To'lovlar   to'lash · qarz · kalendar · cheklar · naqd e'lonlari
🏪 Joyim       savdo joyi · shartnoma · tarif tarixi · pattachi
✉️ Murojaatlar yozishma va yangi murojaat
👤 Profil      shaxsiy ma'lumot · sozlamalar · yordam
```

Beshtadan ortiq element har bir tugmani toraytiradi. Ikkilamchi
bo'limlar sahifa ichidagi ko'rinadigan menyular orqali ochiladi.

---

## Ikki to'lov yo'li — va ular ORASIDAGI FARQ

| | Online to'lov | «Naqd berdim» |
|---|---|---|
| Kim tasdiqlaydi | to'lov provayderi (F-9) | pattachi (F-10) |
| Qachon qarz kamayadi | provayder callback'idan keyin | pattachi tasdiqlagandan keyin |
| Sotuvchi ekranida | «To'lov tasdiqlanmoqda» | «Pattachi tasdig'i kutilmoqda» |

Ikkalasi ham DARHOL «to'landi» demaydi. Bu ataylab: aks holda sotuvchi
qarzi yopilgan deb o'ylab ketardi, keyin esa u qaytib kelardi.

«Naqd berdim» oynasi shuni ochiq yozadi:
*«Pattachi tasdiqlamaguncha bu summa to'lov hisoblanmaydi.»*

E'lonlar holati **To'lovlar → Naqd e'lonlarim** da kuzatiladi:
kutilmoqda · tasdiqlangan · nizoli.

---

## Ekranlar

| Ekran | Yo'l | Nima uchun kerak |
|---|---|---|
| Bosh | `/seller` | bugungi to'lov, qarz, ikkita to'lov tugmasi |
| To'lovlar | `/seller/payments` | to'lash + barcha pul bo'limlariga menyu |
| Qarz tafsiloti | `/seller/payments/debt` | QAYSI kunlar to'lanmagani |
| To'lov kalendari | `/seller/payments/calendar` | oy bo'yicha holat |
| Cheklar / tarix | `/seller/payments/history` | online va naqd to'lovlar |
| Chek kartasi | `/seller/payments/history/{id}` | elektron chek + taqsimot |
| Naqd e'lonlarim | `/seller/payments/cash-declarations` | tasdiq holati |
| Savdo joyim | `/seller/shop` | shartnoma, tarif tarixi, pattachi |
| Murojaatlar | `/seller/support` | yozishma |
| Murojaat | `/seller/support/{id}` | xabarlar tarixi |
| Bildirishnomalar | `/seller/notifications` | chuqur havolalar bilan |
| Profil | `/seller/profile` | niqoblangan telefon, til, yordam, xavfsizlik |

---

## Mobil kirish nuqtalari

| Bo'lim | Kirish nuqtasi | Tap |
|---|---|---|
| To'lash | Bosh → hero tugmasi · To'lovlar sahifasi | 1 |
| Naqd berdim | Bosh → hero tugmasi · Qarz sahifasi | 1 |
| Qarz tafsiloti | Bosh → «Qarz tafsiloti» va «Qarzlarim» | 1 |
| To'lov kalendari | Bosh → Tezkor amallar · «Kalendar» havolasi | 1 |
| Cheklar | Bosh → Tezkor amallar · To'lovlar → menyu | 1 |
| Savdo joyim | Bosh → Tezkor amallar · pastki navigatsiya | 1 |
| Murojaatlar | Bosh → Tezkor amallar · pastki navigatsiya | 1 |
| Bildirishnomalar | Sarlavhadagi qo'ng'iroq | 1 |
| Chek kartasi | Cheklar ro'yxati | 2 |
| Naqd e'lonlarim | To'lovlar → menyu | 2 |
| Murojaat yozishmasi | Murojaatlar ro'yxati | 2 |

---

## Bir nechta savdo joyi

Sotuvchida bir nechta joy bo'lsa, sarlavha yonida **savdo joyi
almashtirgich** chiqadi. Almashtirilganda bosh sahifa, qarz, kalendar va
to'lov bo'limi YANGI shartnoma konteksti bilan qayta so'raladi — bir
joyning qarzi ikkinchisiga ko'rinib qolmaydi.

Bitta joy bo'lsa tugma o'rniga oddiy matn ko'rsatiladi: keraksiz
boshqaruv elementi shovqin bo'lardi.

---

## Soxta qilinmagan narsalar (55-bo'lim)

* **Chek PDF yuklab olish** — backendda hujjat generatsiyasi yo'q.
  Elektron chek sifatida to'lov kartasi to'liq ma'lumot beradi:
  summa, usul, sana, chek raqami va qaysi kunlar yopilgani.
* **Shartnoma faylini yuklab olish** — hujjat fayli yo'q. Buning o'rniga
  shartnoma shartlari (sana, tarif, tarif tarixi) to'liq ko'rsatiladi.
* **Sotuvchi tomonidan QR yaratish** — bunday oqim yo'q; QRni pattachi
  yaratadi, sotuvchi skanerlaydi.
* **Til almashtirish** — hozircha faqat o'zbek tili bor va oyna shuni
  aniq aytadi.
