LabReserve - Kampus Oda ve Ekipman Rezervasyon Sistemi
Mersin Universitesi | Yazilim Muhendisligi (1555032) | 2026-2027 Guz

GRUP UYELERI (Uye B ad-soyad/numara teslim oncesi doldurulacak)
- Uye A: Cem Ali Akgul - 24220030048 -> Cekirdek mimari, DB + sema gecisi (v1->v2),
  rezervasyon is kurallari, eszamanlilik/idempotency, log/metrik/yuk testi.
- Uye B: [Ad Soyad - Ogrenci No] -> Auth/RBAC/IDOR ve guvenlik sertlestirme (v3),
  erisilebilir web arayuzu (4 durum + ARIA), kapsamli testler (pytest/hypothesis/mutasyon),
  GitHub Actions CI.

ORTAM VE BAGIMLILIKLAR
- Python 3.12+ (test edilen surumler: 3.12.10, 3.12.16)
- Paketler: requirements.txt icinde listelenmistir (FastAPI, Uvicorn, Pydantic,
  HTTPX, Pytest, Hypothesis, Ruff).

KURULUM VE CALISTIRMA
1. Bagimliliklari yukle:
   pip install -r requirements.txt

2. Sunucuyu baslat:
   uvicorn app.main:app --reload
   Web Arayuzu    : http://127.0.0.1:8000/ui/
   Swagger UI     : http://127.0.0.1:8000/docs
   Saglik kontrolu: http://127.0.0.1:8000/health
   Metrikler      : http://127.0.0.1:8000/metrics

   Demo hesaplari (yerel gelistirme - DB'de PBKDF2-HMAC-SHA256 ile ozetlenir):
   - Ogrenci A : ogrenci.a@example.edu.tr / OgrenciA!2027
   - Ogrenci B : ogrenci.b@example.edu.tr / OgrenciB!2027
   - Admin     : admin@example.edu.tr     / AdminLab!2027

   Web arayuzu 4 durum demo parametreleri (istemci tarafi):
   - Yukleniyor: http://127.0.0.1:8000/ui/?simulate=slow
   - Hata      : http://127.0.0.1:8000/ui/?simulate=offline

3. Tum test paketini calistir (birim, API, RBAC/IDOR, Hypothesis, UI):
   pytest -v

4. Mutasyon testi gosterimi (3 is/guvenlik kurali mutanti):
   python scripts/mutation_demo.py

5. Eszamanlilik (cift rezervasyon onleme) kaniti:
   python scripts/concurrency_demo.py

6. Yerel yuk testi (p50/p95/p99 gecikme olcumu):
   python scripts/load_test.py

7. Kod kalite kontrolu (lint):
   ruff check app scripts tests

ORNEK GIRDI / CIKTI (Giris + Rezervasyon)
1) POST /api/v1/auth/login
   Body: {"email": "ogrenci.a@example.edu.tr", "password": "OgrenciA!2027"}
   Yanit: 200 OK -> {"access_token": "...", "token_type": "bearer", ...}

2) POST /api/v1/reservations
   Headers:
     Authorization: Bearer <access_token>
     Idempotency-Key: demo-key-001
   Body:
   {
     "resource_id": 1,
     "start_time": "2027-01-15T10:00:00Z",
     "end_time": "2027-01-15T11:00:00Z",
     "purpose": "Bitirme calismasi"
   }
   Beklenen sonuc: Ilk istekte 201 Created ve X-Idempotent-Replay: false.
   Ayni key ve ayni govdeyle tekrar gonderildiginde 201 Created ve X-Idempotent-Replay: true.

DOGRULANANLAR (Uye A + Uye B)
- Yarim-acik [start, end) zaman araligi ve cakisma kontrolu
- Atomik SQLite transaction (BEGIN IMMEDIATE) ile eszamanli cift rezervasyon onleme
- Idempotency-Key tekrar oynatma ve farkli govdeyle kullanimda 409 reddi
- v001 -> v002 -> v003 geriye donuk uyumlu sema gecisi
- JSON yapilandirilmis log (X-Correlation-ID) ve /metrics (p50/p95/p99)
- PBKDF2-HMAC-SHA256 (600.000 iterasyon) parola hashleme, SHA-256 oturum tokenlari,
  kaba kuvvet korumasi (5 hatada 429) ve oturum sonlandirma (/auth/logout)
- RBAC (student / admin), IDOR/sahiplik korumasi (cancel ve check-in 403) ve
  yalnizca admin erisimli /api/v1/admin/audit-logs ucu
- OWASP WSTG kontrol tablosu (docs/owasp_wstg_checklist.md)
- Erisilebilir sade HTML/CSS/JS arayuz (app/static/, 4 zorunlu durum, klavye + ARIA)
- 66 pytest testi (Hypothesis ozellik testleri dahil) ve 3/3 (%100) mutasyon testi
- GitHub Actions CI akisi (.github/workflows/ci.yml: ruff check + pytest -v)

BILINEN SINIRLILIKLAR
- Yerel gelistirmede HTTPS/TLS sonlandirma ters vekil (Nginx/Caddy) arkasinda yapilmalidir.
- Kaba kuvvet sayaci surec-ici bellektedir; coklu worker ortaminda Redis'e tasinmalidir.
- Tarayici demo arayuzu token'i sessionStorage'da saklar; uretimde HttpOnly/Secure cerez onerilir.
