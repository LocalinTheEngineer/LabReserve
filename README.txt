LabReserve - Kampus Oda ve Ekipman Rezervasyon Sistemi
Mersin Universitesi | Yazilim Muhendisligi (1555032) | 2026-2027 Guz

GRUP UYELERI (Uye B bilgileri teslim oncesi guncellenecek)
- Uye A: Cem Ali Akgul - 24220030048 -> Cekirdek mimari, DB + sema gecisi (v1->v2),
  rezervasyon is kurallari, eszamanlilik/idempotency, log/metrik/yuk testi.
- Uye B: [Ad Soyad - Ogrenci No] -> Auth/RBAC/IDOR ve guvenlik sertlestirme,
  erisilebilir web arayuzu, kapsamli testler (pytest/hypothesis/mutasyon), CI.

ORTAM VE BAGIMLILIKLAR
- Python 3.12+ (test edilen surum: 3.12.10)
- Paketler: requirements.txt icinde listelenmistir (FastAPI, Uvicorn, Pydantic,
  HTTPX, Pytest, Ruff).

KURULUM VE CALISTIRMA
1. Bagimliliklari yukle (gerekirse):
   pip install -r requirements.txt

2. Sunucuyu baslat:
   uvicorn app.main:app --reload
   Swagger UI: http://127.0.0.1:8000/docs
   Saglik kontrolu: http://127.0.0.1:8000/health
   Metrikler: http://127.0.0.1:8000/metrics

3. Cekirdek testleri calistir:
   pytest -v

4. Eszamanlilik (cift rezervasyon onleme) kaniti:
   python scripts/concurrency_demo.py

5. Yerel yuk testi (p50/p95/p99 gecikme olcumu):
   python scripts/load_test.py

6. Kod kalite kontrolu (lint):
   ruff check app scripts tests

ORNEK GIRDI / CIKTI (POST /api/v1/reservations)
Header: Idempotency-Key: demo-key-001
Body:
{
  "user_id": 1,
  "resource_id": 1,
  "start_time": "2027-01-15T10:00:00Z",
  "end_time": "2027-01-15T11:00:00Z",
  "purpose": "Bitirme calismasi"
}
Beklenen sonuc: Ilk istekte 201 Created ve X-Idempotent-Replay: false.
Ayni key ve ayni govdeyle tekrar gonderildiginde 201 Created ve X-Idempotent-Replay: true.

DOGRULANANLAR (Uye A)
- Yarim-acik [start, end) zaman araligi ve cakisma kontrolu
- Atomik SQLite transaction (BEGIN IMMEDIATE) ile eszamanli cift rezervasyon onleme
- Idempotency-Key tekrar oynatma ve farkli govdeyle kullanimda 409 reddi
- v001 -> v002 geriye donuk uyumlu sema gecisi
- JSON yapilandirilmis log (X-Correlation-ID) ve /metrics (p50/p95/p99)

BILINEN SINIRLILIKLAR / BEKLEYEN ISLER (Uye B)
- Kimlik dogrulama, rol kontrolu (RBAC) ve sahiplik/IDOR denetimi (Hafta 9)
  bu cekirdek dalda henuz eklenmemistir; Uye B tarafindan ayri branch uzerinde
  gelistirilecektir.
- Web arayuzu (HTML/CSS/JS, erisilebilirlik ve yukleniyor/bos/hata/basari
  durumlari) ve GitHub Actions CI akisi Uye B dalinda tamamlanacaktir.
