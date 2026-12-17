# Rollar va ruxsatlar matritsasi

> Bu fayl `apps/roles/constants.py` dan **avtomatik** hosil qilingan.
> Kodni o'zgartirsangiz, uni qayta hosil qiling.

## Qamrov darajalari

| Rol | Qamrov | Mini App paneli | Admin panelga kiradi |
|---|---|---|---|
| `OWNER` | ORGANIZATION | — | ✅ |
| `SUPER_ADMIN` | ORGANIZATION | — | ✅ |
| `MARKET_ADMIN` | MARKET | — | ✅ |
| `FINANCE_ADMIN` | MARKET | — | ✅ |
| `CASHIER` | MARKET | cashier | ✅ |
| `SECTOR_MANAGER` | SECTOR | — | ✅ |
| `COLLECTOR` | SECTOR | collector | · |
| `SELLER` | SELF | seller | · |
| `AUDITOR` | ORGANIZATION | — | ✅ |

## Ruxsatlar matritsasi

| Ruxsat | OWNER | SUPER_ | MARKET | FINANC | CASHIE | SECTOR | COLLEC | SELLER | AUDITO |
|---|---|---|---|---|---|---|---|---|---|
| `user.view` | ✅ | ✅ | ✅ | ✅ | · | ✅ | · | · | ✅ |
| `user.create` | ✅ | ✅ | ✅ | · | · | · | · | · | · |
| `user.update` | ✅ | ✅ | ✅ | · | · | · | · | · | · |
| `user.suspend` | ✅ | ✅ | ✅ | · | · | · | · | · | · |
| `user.telegram_unlink` | ✅ | ✅ | ✅ | · | · | · | · | · | · |
| `role.assign` | ✅ | ✅ | ✅ | · | · | · | · | · | · |
| `structure.view` | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | · | ✅ |
| `structure.manage` | ✅ | ✅ | ✅ | · | · | · | · | · | · |
| `tenant.manage` | ✅ | ✅ | ✅ | · | · | ✅ | · | · | · |
| `contract.manage` | ✅ | ✅ | ✅ | · | · | · | · | · | · |
| `billing.view` | ✅ | ✅ | ✅ | ✅ | · | ✅ | ✅ | · | ✅ |
| `billing.run` | ✅ | ✅ | · | ✅ | · | · | · | · | · |
| `billing.charge_manual` | ✅ | ✅ | · | ✅ | · | · | · | · | · |
| `billing.charge_cancel` | ✅ | ✅ | · | ✅ | · | · | · | · | · |
| `billing.rate_manage` | ✅ | ✅ | · | ✅ | · | · | · | · | · |
| `billing.health_view` | ✅ | ✅ | ✅ | ✅ | · | · | · | · | ✅ |
| `payment.view` | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | · | ✅ |
| `payment.initiate_online` | ✅ | ✅ | · | · | · | · | · | ✅ | · |
| `payment.reverse` | ✅ | · | · | ✅ | · | · | · | · | · |
| `cash.declare` | ✅ | ✅ | · | · | · | · | · | ✅ | · |
| `cash.confirm` | ✅ | ✅ | · | · | · | · | ✅ | · | · |
| `cash.dispute_resolve` | ✅ | ✅ | ✅ | ✅ | · | · | · | · | · |
| `handover.create` | ✅ | ✅ | · | · | · | · | ✅ | · | · |
| `handover.confirm` | ✅ | ✅ | · | · | ✅ | · | · | · | · |
| `cashbox.view` | ✅ | ✅ | ✅ | ✅ | ✅ | · | · | · | ✅ |
| `cashbox.adjust` | ✅ | · | · | ✅ | · | · | · | · | · |
| `qr.create` | ✅ | ✅ | · | · | · | · | ✅ | · | · |
| `report.view` | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | · | · | ✅ |
| `audit.view` | ✅ | ✅ | ✅ | ✅ | · | · | · | · | ✅ |
| `self.view` | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |

Ustun qisqartmalari: `OWNER` = OWNER, `SUPER_` = SUPER_ADMIN, `MARKET` = MARKET_ADMIN, `FINANC` = FINANCE_ADMIN, `CASHIE` = CASHIER, `SECTOR` = SECTOR_MANAGER, `COLLEC` = COLLECTOR, `SELLER` = SELLER, `AUDITO` = AUDITOR

## Qanday qo'llaniladi

```python
class ManualChargeCreateView(APIView):
    permission_classes = [RequirePermission]
    required_permission = Permission.BILLING_CHARGE_MANUAL
```

Har bir so'rovda `core/authentication.py` foydalanuvchini bazadan o'qiydi,
holat darvozasidan o'tkazadi va `build_access_context()` orqali ruxsatlarni
**qayta hisoblaydi**. Rol tokenda saqlanmaydi.

## Ikki ajratilgan auditoriya

| | Mini App | Admin |
|---|---|---|
| Autentifikatsiya | Telegram `initData` | login + parol (Argon2) |
| Token `aud` | `miniapp` | `admin` |
| Access muddati | 1 soat | 30 daqiqa |
| Refresh | yo'q (initData qayta beriladi) | 24 soat, bazada bekor qilinadi |
| Qo'shimcha shart | Telegram LINKED | boshqaruv roli TALAB QILINADI |

Bir auditoriya tokeni ikkinchisida **ishlamaydi** — bu test bilan
qulflangan (`core/tests/test_authentication.py`).

