# Git Is Akisi, Cakisma ve Inceleme Kaniti (Hafta 7)

Bu belge, `LabReserve` deposunda olusturulan gercek dal (branch), birlestirme (merge),
metinsel cakisma (textual conflict) cozumu ve davranissal celiski (behavioral conflict)
analizini kaydeder.

## 1. Metinsel Cakisma Senaryosu
- `feat/policy-defaults` dalinda (`c6d13d9`): adil kullanim gerekcesiyle
  `max_active_reservations_per_user` varsayilan degeri `3 -> 2` yapildi.
- `main` dalinda (`1401f50`): sinav haftasi esnekligi gerekcesiyle ayni satir
  `3 -> 4` yapildi.
- `git merge feat/policy-defaults` calistirildiginda `app/config.py` dosyasinda
  gercek metinsel cakisma olustu:

```python
<<<<<<< HEAD
    max_active_reservations_per_user: int = int(  # Exam-week cap
        os.getenv("LABRESERVE_MAX_ACTIVE_PER_USER", "4")
=======
    max_active_reservations_per_user: int = int(  # Strict fair-use cap
        os.getenv("LABRESERVE_MAX_ACTIVE_PER_USER", "2")
>>>>>>> feat/policy-defaults
```

## 2. Cozum Karari ve Davranissal Celiski Analizi
- **Davranissal celiski:** Iki dal yalnizca ayni satiri degistirmedigi gibi,
  ayni urun kuralinda zit hedefler tasiyordu (adil kullanim vs yogun donem esnekligi).
- **Cozum:** Varsayilan deger dengeli `3` olarak sabitlendi; ozel donemlerde
  `LABRESERVE_MAX_ACTIVE_PER_USER` ortam degiskeni ile kod degistirmeden
  uyarlanabilmesi korundu.
- Cozum sonrasi `pytest -v` ile cekirdek testlerin gectigi dogrulanarak merge
  commit olusturuldu.

## 3. Uye B Icin Hazir Dal Akisi
Uye B (auth/RBAC/IDOR, web arayuzu, kapsamli test, CI) calismalarini `main`
dalindan turetilecek `feat/auth-ui-ci` dalinda yapip Pull Request ile incelemeye
sunmalidir.
