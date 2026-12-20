# LabReserve Mimari, Modeller ve Uctan Uca Izlenebilirlik

## 1. Bilesen Mimarisi (Hafta 5 ve Hafta 6)

```mermaid
flowchart LR
    U["Ogrenci / Lab Sorumlusu"] --> API["FastAPI Uygulama Katmani\n(app/main.py)"]
    API --> MW["Gozlemlenebilirlik Katmani\n(JSON Log + X-Correlation-ID + Metrics)"]
    API --> SVC["Is Akisi ve Idempotency Katmani\n(app/service.py)"]
    SVC --> DOM["Saf Domain Kurallari\n(app/domain.py)"]
    SVC --> CLK["Saat Soyutlamasi\n(app/clock.py)"]
    SVC --> REPO["Veri Erisim Katmani\n(app/repository.py)"]
    REPO --> DB[("SQLite WAL\n(BEGIN IMMEDIATE)")]
    MIG["Sema Gecis Yurutucusu\n(app/migrator.py)"] --> DB
```

## 2. Rezervasyon Durum Makinesi (Hafta 3)

```mermaid
stateDiagram-v2
    [*] --> confirmed: Rezervasyon olustur (cakisma yok)
    confirmed --> checked_in: Giris yap (check-in)
    confirmed --> cancelled: Iptal et
    confirmed --> expired: Suresi doldu (auto-expire)
    checked_in --> [*]
    cancelled --> [*]
    expired --> [*]
```

## 3. Idempotent ve Eszamanli Rezervasyon Olusturma Akisi (Hafta 6)

```mermaid
sequenceDiagram
    participant C as Istemci
    participant API as FastAPI
    participant SVC as ReservationService
    participant DB as SQLite (WAL)

    C->>API: POST /api/v1/reservations (Idempotency-Key)
    API->>SVC: create_reservation(...)
    SVC->>SVC: validate_reservation_window()
    SVC->>DB: BEGIN IMMEDIATE
    alt Idempotency-Key mevcut ve hash ayni
        DB-->>SVC: Kayitli yanit
        SVC->>DB: COMMIT
        SVC-->>API: 201 (X-Idempotent-Replay: true)
    else Idempotency-Key mevcut ama govde farkli
        SVC->>DB: ROLLBACK
        SVC-->>API: 409 IDEMPOTENCY_KEY_REUSE
    else Yeni istek
        SVC->>DB: Cakisma ve aktif limit kontrolu
        alt Cakisma var
            SVC->>DB: ROLLBACK
            SVC-->>API: 409 TIME_SLOT_CONFLICT
        else Cakisma yok
            SVC->>DB: INSERT reservations + audit_logs + idempotency_keys
            SVC->>DB: COMMIT
            SVC-->>API: 201 (X-Idempotent-Replay: false)
        end
    end
```

## 4. Uctan Uca Karar Izlenebilirligi (Hafta 14)

Tek bir kritik muhendislik kararinin yasam dongusu izi: **"Cift rezervasyonun onlenmesi ve idempotent olusturma"**.

1. **Ihtiyac (Hafta 1):** Iki ogrenci ayni anda ayni odayi veya ekipmani rezerve edememeli; ag kesintisi nedeniyle tekrarlanan istek iki farkli kayit uretmemelidir.
2. **Gereksinim (Hafta 2):** Yarim-acik `[start, end)` araliginda cakisan ikinci istek `409 TIME_SLOT_CONFLICT`, bitisik aralik ise `201 Created` donmelidir. Ayni `Idempotency-Key` ve ayni govdeyle tekrarlanan istek yeni satir eklemeden onceki `201` yanitini dondurmelidir.
3. **Model (Hafta 3):** Yukaridaki durum makinesi ve sira diyagrami ile cakisma/idempotency davranisi tanimlandi.
4. **Tasarim (Hafta 5-6):** `domain.py` saf kural fonksiyonlari, `db.py` `BEGIN IMMEDIATE` yazma kilidi ve `service.py` SHA-256 istek ozeti dogrulamasi ayrildi.
5. **Dogrulama (Hafta 8):** `tests/test_core_reliability.py` (6/6 gecti) ve `scripts/concurrency_demo.py` (20 paralel istekten 1 adet `201`, 19 adet `409`).
6. **Isletim & Olcum (Hafta 11):** `scripts/load_test.py` (120 istek, `40` idempotent replay, erisilebilirlik `1.0`, `p50=1.423 ms`, `p95=4.188 ms`, `p99=5.978 ms`).
7. **Evrim & Bakim (Hafta 12):** `v002_add_purpose_and_checkin.sql` gecisi ile mevcut kurallar bozulmadan `purpose` ve `checked_in_at` alanlari eklendi.
