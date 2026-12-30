# Sema Gecisi Notlari (v001 -> v002)

## Amac (Hafta 12: Bakim ve Evrim)
`v001_initial` semasinda yer alan `reservations` tablosuna mevcut kayitlari bozmadan iki yeni alan eklenmistir:

1. `purpose TEXT NOT NULL DEFAULT 'Genel Calisma'`
2. `checked_in_at TEXT` (NULL izinli)

## Geriye Donuk Uyumluluk
- `v001` uzerinde olusturulmus eski rezervasyon satirlari gecis sirasinda silinmez veya kilitlenmez; `purpose` alani otomatik olarak `'Genel Calisma'`, `checked_in_at` alani `NULL` degerini alir.
- `ReservationRepository._has_purpose_column()` kontrolu sayesinde uygulama kodu eski sema uzerinde de cokmeden calisabilir.
- `ENABLE_PURPOSE_FIELD=false` ozellik bayragi ile yeni alan API davranisinda anlik olarak devre disi birakilabilir.

## Geri Donus (Rollback) Kosullari ve Stratejisi
- Eger `v002` sonrasi beklenmeyen bir uygulama hatasi gorulurse:
  1. Oncelikle `ENABLE_PURPOSE_FIELD=false` ile ozellik bayragi kapatilir (veri kaybi yok).
  2. SQLite tablo yedegi (`data/labreserve.db.bak`) geri yuklenir veya `v002` sutunlarini icermeyen yedek semaya donulur.
- Not: Uretimde SQLite yerine PostgreSQL kullanilirsa expand-and-contract (genislet-ve-daralt) stratejisi onerilir.

## v002 -> v003 Gecisi (Hafta 9: Kimlik Dogrulama ve Oturumlar - Uye B)
- `users` tablosuna `password_hash TEXT` (NULL izinli) sutunu eklenir; mevcut v001/v002 kullanici satirlari bozulmaz.
- `auth_sessions` tablosu yalnizca oturum token'larinin `SHA-256` ozetini (`token_hash`) ve son kullanma/iptal zamanlarini saklar.
- `audit_logs(created_at)` indeksi admin denetim kaydi sorgularini hizlandirir.

