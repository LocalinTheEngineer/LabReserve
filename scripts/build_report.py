"""Build the LabReserve thesis-formatted DOCX report following course template rules."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parent.parent
OUT_DOCX = ROOT / "LabReserve_Proje_Raporu_Taslak_v03.docx"
SUPPORT_DIR = ROOT / "submission_support"
FIG_DIR = ROOT / "docs" / "figures"
BENCH_FILE = ROOT / "data" / "benchmark_results.json"
RETRY_FILE = ROOT / "data" / "retry_comparison.json"
RESOURCE_FILE = ROOT / "data" / "resource_comparison.json"


def set_cell_shading(cell, fill_hex: str) -> None:
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def set_table_borders(table) -> None:
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        '<w:top w:val="single" w:sz="6" w:space="0" w:color="4A5568"/>'
        '<w:bottom w:val="single" w:sz="6" w:space="0" w:color="4A5568"/>'
        '<w:insideH w:val="single" w:sz="4" w:space="0" w:color="CBD5E0"/>'
        '<w:left w:val="none"/><w:right w:val="none"/><w:insideV w:val="none"/>'
        "</w:tblBorders>"
    )
    tblPr.append(borders)


def add_page_number_field(paragraph, fmt: str = "decimal") -> None:
    run = paragraph.add_run()
    fldChar1 = OxmlElement("w:fldChar")
    fldChar1.set(qn("w:fldCharType"), "begin")
    instrText = OxmlElement("w:instrText")
    instrText.set(qn("xml:space"), "preserve")
    instrText.text = f" PAGE \\* {fmt} "
    fldChar2 = OxmlElement("w:fldChar")
    fldChar2.set(qn("w:fldCharType"), "end")
    run._r.append(fldChar1)
    run._r.append(instrText)
    run._r.append(fldChar2)


def set_section_page_numbering(section, fmt: str = "decimal", start: int = 1) -> None:
    sectPr = section._sectPr
    pgNumType = sectPr.find(qn("w:pgNumType"))
    if pgNumType is None:
        pgNumType = OxmlElement("w:pgNumType")
        sectPr.append(pgNumType)
    pgNumType.set(qn("w:fmt"), fmt)
    pgNumType.set(qn("w:start"), str(start))


def add_styled_table(doc: Document, headers: list[str], rows: list[list[str]], col_widths=None):
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(table)
    hdr_cells = table.rows[0].cells
    for i, text in enumerate(headers):
        hdr_cells[i].text = text
        set_cell_shading(hdr_cells[i], "E2E8F0")
        for p in hdr_cells[i].paragraphs:
            p.paragraph_format.space_before = Pt(3)
            p.paragraph_format.space_after = Pt(3)
            for r in p.runs:
                r.bold = True
                r.font.name = "Times New Roman"
                r.font.size = Pt(9.5)
    for r_idx, row in enumerate(rows):
        cells = table.rows[r_idx + 1].cells
        for c_idx, val in enumerate(row):
            cells[c_idx].text = str(val)
            for p in cells[c_idx].paragraphs:
                p.paragraph_format.space_before = Pt(2)
                p.paragraph_format.space_after = Pt(2)
                for r in p.runs:
                    r.font.name = "Times New Roman"
                    r.font.size = Pt(9.0)
    if col_widths:
        for row in table.rows:
            for idx, w in enumerate(col_widths):
                row.cells[idx].width = Cm(w)
    p_after = doc.add_paragraph()
    p_after.paragraph_format.space_after = Pt(4)
    return table


def add_p(doc: Document, text: str, bold_prefix: str | None = None, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_after: int = 6):
    p = doc.add_paragraph()
    p.alignment = align
    p.paragraph_format.line_spacing = 1.15
    p.paragraph_format.space_after = Pt(space_after)
    if bold_prefix:
        rb = p.add_run(bold_prefix)
        rb.bold = True
        rb.font.name = "Times New Roman"
        rb.font.size = Pt(11)
    r = p.add_run(text)
    r.font.name = "Times New Roman"
    r.font.size = Pt(11)
    return p


def add_bullet(doc: Document, text: str, bold_prefix: str | None = None):
    p = doc.add_paragraph(style="List Bullet")
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.space_after = Pt(3)
    if bold_prefix:
        rb = p.add_run(bold_prefix)
        rb.bold = True
        rb.font.name = "Times New Roman"
        rb.font.size = Pt(10.5)
    r = p.add_run(text)
    r.font.name = "Times New Roman"
    r.font.size = Pt(10.5)
    return p


def add_code_block(doc: Document, code: str):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.6)
    p.paragraph_format.space_before = Pt(3)
    p.paragraph_format.space_after = Pt(6)
    pPr = p._p.get_or_add_pPr()
    pPr.append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="F7FAFC"/>'))
    r = p.add_run(code)
    r.font.name = "Consolas"
    r.font.size = Pt(8.5)
    return p


def add_h1(doc: Document, title: str, page_break: bool = True):
    if page_break:
        doc.add_page_break()
    h = doc.add_heading(title, level=1)
    h.paragraph_format.space_before = Pt(6)
    h.paragraph_format.space_after = Pt(8)
    for r in h.runs:
        r.font.name = "Times New Roman"
        r.font.size = Pt(13)
        r.font.color.rgb = RGBColor(0x1A, 0x20, 0x2C)
        r.bold = True
    return h


def add_h2(doc: Document, title: str):
    h = doc.add_heading(title, level=2)
    h.paragraph_format.space_before = Pt(10)
    h.paragraph_format.space_after = Pt(4)
    for r in h.runs:
        r.font.name = "Times New Roman"
        r.font.size = Pt(11.5)
        r.font.color.rgb = RGBColor(0x2D, 0x37, 0x48)
        r.bold = True
    return h


def add_h3(doc: Document, title: str):
    h = doc.add_heading(title, level=3)
    h.paragraph_format.space_before = Pt(8)
    h.paragraph_format.space_after = Pt(3)
    for r in h.runs:
        r.font.name = "Times New Roman"
        r.font.size = Pt(11)
        r.font.color.rgb = RGBColor(0x2D, 0x37, 0x48)
        r.bold = True
        r.italic = True
    return h


def add_caption(doc: Document, text: str, space_before: int = 4, space_after: int = 4, center: bool = False):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER if center else WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.space_after = Pt(space_after)
    r = p.add_run(text)
    r.font.name = "Times New Roman"
    r.font.size = Pt(9.5)
    r.italic = True
    return p


def add_figure(doc: Document, img_path: Path, caption: str, width_cm: float = 13.5):
    p_img = doc.add_paragraph()
    p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_img.paragraph_format.space_before = Pt(4)
    p_img.paragraph_format.space_after = Pt(2)
    run = p_img.add_run()
    run.add_picture(str(img_path), width=Cm(width_cm))
    add_caption(doc, caption, space_before=2, space_after=8, center=True)


def load_csv_rows(path: Path) -> tuple[list[str], list[list[str]]]:
    with path.open("r", encoding="utf-8") as f:
        reader = list(csv.reader(f))
    return reader[0], reader[1:]


def main() -> None:
    bench = json.loads(BENCH_FILE.read_text(encoding="utf-8"))
    retry = json.loads(RETRY_FILE.read_text(encoding="utf-8"))
    resource = json.loads(RESOURCE_FILE.read_text(encoding="utf-8"))
    lat = bench["server_metrics"]["latency_ms"]
    avail = bench["server_metrics"]["availability_ratio"]

    doc = Document()

    # Global Normal style
    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(11)

    # Configure Section 1 (Cover + Front matter, Roman numerals)
    s1 = doc.sections[0]
    s1.page_width = Cm(21.0)
    s1.page_height = Cm(29.7)
    s1.top_margin = Cm(2.5)
    s1.bottom_margin = Cm(2.5)
    s1.left_margin = Cm(2.5)
    s1.right_margin = Cm(2.5)
    s1.different_first_page_header_footer = True
    set_section_page_numbering(s1, fmt="lowerRoman", start=1)
    p_ftr1 = s1.footer.paragraphs[0]
    p_ftr1.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    add_page_number_field(p_ftr1, fmt="roman")

    # ==================== COVER PAGE (i) ====================
    def cover_line(text: str, size: int = 12, bold: bool = False, space_before: int = 0, space_after: int = 6):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(space_before)
        p.paragraph_format.space_after = Pt(space_after)
        r = p.add_run(text)
        r.font.name = "Times New Roman"
        r.font.size = Pt(size)
        r.bold = bold
        return p

    cover_line("LABRESERVE: KAMPÜS ODA VE EKİPMAN REZERVASYON SİSTEMİ", size=15, bold=True, space_before=55, space_after=40)
    cover_line("DERS PROJESİ RAPORU", size=13, space_after=48)
    cover_line("Cem Ali Akgül — 24220030048", size=12, space_after=4)
    cover_line("Halil Baran AKBULUT — 24220030072", size=12, space_after=50)
    cover_line("MERSİN ÜNİVERSİTESİ", size=12, space_after=4)
    cover_line("Mühendislik Fakültesi / Bilgisayar Mühendisliği Bölümü", size=12, space_after=44)
    cover_line("Yazılım Mühendisliği (1555032)", size=12, space_after=44)
    cover_line("DERSİN ÖĞRETİM ELEMANI", size=12, space_after=16)
    cover_line("Furkan Gözükara", size=12, space_after=4)
    cover_line("2026–2027 Güz Dönemi", size=12, space_after=4)
    cover_line("Final Teslimi (Taslak)", size=12, space_after=4)
    cover_line("Sürüm 0.3 — 20 Aralık 2026", size=12, space_after=55)
    cover_line("MERSİN", size=12, space_after=4)
    cover_line("Aralık 2026", size=12)

    # ==================== PAGE ii: AKADEMIK DURUSTLUK ====================
    add_h1(doc, "AKADEMİK DÜRÜSTLÜK VE KATKI BEYANI")
    add_p(
        doc,
        "Bu rapor, LabReserve projesi kapsamında iki kişilik ekip çalışmasıyla üretilen doğrulanabilir "
        "kod, test, ölçüm ve mimari kararların dürüst bir kaydıdır. Yararlanılan kaynaklar APA 7 "
        "biçiminde Kaynaklar bölümünde listelenmiş; geliştirme sürecinde kullanılan yapay zekâ desteği "
        "Ek A bölümünde ve submission_support/AI_Assistance.csv dosyasında tarih, model, görev, kabul "
        "kararı ve bağımsız doğrulama kanıtıyla kayıt altına alınmıştır. Hiçbir ölçüm veya test sonucu "
        "uydurulmamıştır. Henüz tamamlanmamış olan Üye B görevleri (kimlik doğrulama, RBAC/IDOR denetimi, "
        "erişilebilir web arayüzü, property-based/mutasyon testleri ve GitHub Actions CI akışı) bu taslakta "
        "açıkça planlanan/kısmi olarak işaretlenmiştir.",
    )
    add_p(
        doc,
        "Cem Ali Akgül (24220030048), 20 Aralık 2026 — Çekirdek mimari, SQLite WAL ve v001->v002 şema "
        "geçişi, eşzamanlılık/idempotency servisi, gözlemlenebilirlik ve yerel yük testi.\n"
        "Halil Baran AKBULUT (24220030072), 30 Aralık 2026 — Kimlik doğrulama/RBAC/IDOR, erişilebilir web arayüzü, "
        "kapsamlı test paketi ve CI otomasyonu.",
    )

    # ==================== PAGE iii: OZET ====================
    add_h1(doc, "ÖZET")
    add_p(doc, "LABRESERVE: KAMPÜS ODA VE EKİPMAN REZERVASYON SİSTEMİ", align=WD_ALIGN_PARAGRAPH.LEFT, space_after=8)
    add_p(
        doc,
        "Üniversite yerleşkelerindeki laboratuvar, sessiz çalışma odası ve taşınabilir ekipmanların "
        "paylaşımında eşzamanlı rezervasyon çakışmaları, ağ kesintisi sonrası çift kayıt oluşumu ve "
        "izlenebilirlik eksikliği temel güvenilirlik sorunlarıdır. Bu çalışma, Yazılım Mühendisliği "
        "(1555032) dersi kapsamında iki kişilik ekipçe geliştirilen LabReserve sistemini ve 14 haftalık "
        "müfredatın somut mühendislik kanıtlarını sunar. Python 3.12, FastAPI ve SQLite (WAL kipi) "
        "kullanılarak katmanlı bir çekirdek mimari kurulmuş; yarım-açık zaman aralığı kuralları, "
        "BEGIN IMMEDIATE atomik yazma kilidi, SHA-256 doğrulamalı Idempotency-Key desteği, saat "
        "soyutlaması (Clock injection), geriye dönük uyumlu v001->v002 şema geçişi ve korelasyon "
        "kimlikli JSON günlük/metrik altyapısı uygulanmıştır. Gerçekleştirilen doğrulamalarda 6/6 "
        "çekirdek test geçmiş (pytest), aynı slota yönlendirilen 20 paralel istekten yalnızca 1 adedi "
        "201 Created ve 19 adedi 409 Conflict olarak sonuçlanmıştır. 120 istekli yerel yük testinde "
        "erişilebilirlik oranı 1,00; gecikme değerleri ise p50=1,423 ms, p95=4,188 ms ve p99=5,978 ms "
        "olarak ölçülmüştür. Ekip içi iş bölümü gereği kimlik doğrulama/IDOR koruması, erişilebilir "
        "web arayüzü, mutasyon/özellik tabanlı testler ve sürekli entegrasyon hattı ikinci üyenin "
        "geliştirme dalında tamamlanacak biçimde planlanmış ve raporda açıkça ayrılmıştır.",
    )
    add_p(doc, "Yazılım mühendisliği, rezervasyon sistemi, eşzamanlılık, idempotentlik, gözlemlenebilirlik.", bold_prefix="Anahtar kelimeler: ")

    # ==================== PAGE iv: ABSTRACT ====================
    add_h1(doc, "ABSTRACT")
    add_p(doc, "LABRESERVE: CAMPUS ROOM AND EQUIPMENT RESERVATION SYSTEM", align=WD_ALIGN_PARAGRAPH.LEFT, space_after=8)
    add_p(
        doc,
        "Shared university laboratories, study rooms, and portable equipment frequently suffer from "
        "concurrent double-booking races, duplicate records caused by network retries, and poor "
        "operational traceability. This report presents LabReserve, a two-member engineering project "
        "built for the Software Engineering course (1555032) to provide concrete, verifiable evidence "
        "across the 14-week syllabus. Using Python 3.12, FastAPI, and SQLite in WAL mode, a layered "
        "core architecture was implemented featuring half-open interval conflict rules, atomic "
        "BEGIN IMMEDIATE transactions, SHA-256 verified Idempotency-Key handling, injectable clocks "
        "for deterministic testing, a backward-compatible v001-to-v002 schema migration, and structured "
        "JSON logging with correlation IDs and in-memory metrics. Verification confirmed that 6 of 6 "
        "core reliability tests passed, and a 20-thread concurrency race against the same slot yielded "
        "exactly 1 HTTP 201 Created response and 19 HTTP 409 Conflict rejections. In a 120-request local "
        "ASGI benchmark, observed availability was 1.00 with p50=1.423 ms, p95=4.188 ms, and p99=5.978 ms. "
        "Remaining Member B deliverables, namely RBAC/IDOR security enforcement, an accessible web UI, "
        "property-based/mutation tests, and GitHub Actions CI, are explicitly marked as planned work "
        "rather than completed results.",
    )
    add_p(doc, "software engineering, reservation system, concurrency control, idempotency, observability.", bold_prefix="Keywords: ")

    # ==================== PAGE v: ICINDEKILER ====================
    add_h1(doc, "İÇİNDEKİLER")
    add_p(
        doc,
        "Not: Bu liste teslim öncesi Word içerisinde 'Başvurular -> İçindekiler Tablosu -> Otomatik Tablo' "
        "komutuyla güncellenmelidir. Tüm başlıklar Word Heading 1/2/3 stilleriyle biçimlendirilmiştir.",
        space_after=8,
    )
    toc_lines = [
        "AKADEMİK DÜRÜSTLÜK VE KATKI BEYANI",
        "ÖZET",
        "ABSTRACT",
        "TABLOLAR DİZİNİ",
        "ŞEKİLLER DİZİNİ",
        "KISALTMALAR VE SİMGELER",
        "GEREKSİNİM, KANIT VE KATKI DİZİNİ",
        "1. GİRİŞ",
        "2. KAYNAK ARAŞTIRMASI",
        "   2.1. İlgili çalışmalar ve temel kavramlar",
        "   2.2. Sentez ve proje kararlarına etkisi",
        "3. MATERYAL VE YÖNTEM",
        "   3.1. Gereksinimler, materyaller ve çalışma ortamı",
        "   3.2. Tasarım, seçenekler ve uygulama (Hafta 3–12)",
        "   3.3. Yeniden çalıştırma ve değerlendirme yöntemi",
        "4. BULGULAR VE TARTIŞMA",
        "   4.1. Gerçekleşen çıktı ve değerlendirme sonuçları",
        "   4.2. Düzeltmeler, Git çakışması ve karşılaştırmalı tartışma",
        "   4.3. Sınırlılıklar ve geçerlilik",
        "5. SONUÇLAR VE ÖNERİLER",
        "KAYNAKLAR",
        "EKLER (Ek A ve Ek B)",
    ]
    for line in toc_lines:
        p = doc.add_paragraph(line)
        p.paragraph_format.space_after = Pt(2)
        for r in p.runs:
            r.font.name = "Times New Roman"
            r.font.size = Pt(10.5)

    # ==================== PAGE vi: TABLOLAR & SEKILLER ====================
    add_h1(doc, "TABLOLAR DİZİNİ")
    for t in [
        "Tablo 2.1. İlgili çalışmaların ve teknik kaynakların karşılaştırılması",
        "Tablo 3.1. Çalışma ortamı, araç sürümleri ve kullanım rolleri",
        "Tablo 3.2. Temel işlevsel ve kalite gereksinimleri ile kabul ölçütleri",
        "Tablo 3.3. İki haftalık yinelemeli plan, WIP sınırları ve darboğaz analizi (Hafta 4)",
        "Tablo 3.4. Mimari ve tasarım alternatiflerinin karşılaştırılması (Hafta 5–6)",
        "Tablo 3.5. Özellik bayrakları, teslim geçiş ölçütleri ve geri alma kararları (Hafta 10)",
        "Tablo 3.6. Teknik borç, bakım öncelikleri ve özellik kaldırma planı (Hafta 12)",
        "Tablo 4.1. Hedefler ve doğrulanan gerçek sonuçlar",
        "Tablo 4.2. Ağ tekrarı karşılaştırması: Idempotency-Key etkisi (10 ardışık deneme)",
        "Tablo 4.3. Görev başına yerel süre ve tepe bellek karşılaştırması (50 yineleme)",
        "Tablo 4.4. SLI/SLO ve eyleme dönük uyarı kuralları (Hafta 11)",
        "Tablo 4.5. Çift rezervasyon önleme kararının uçtan uca izlenebilirlik zinciri (Hafta 14)",
    ]:
        p = doc.add_paragraph(t)
        p.paragraph_format.space_after = Pt(3)

    add_h1(doc, "ŞEKİLLER DİZİNİ")
    for f in [
        "Şekil 3.1. LabReserve katmanlı bileşen mimarisi (Hafta 5 ve Hafta 6)",
        "Şekil 3.2. Rezervasyon sonlu durum makinesi (Hafta 3)",
        "Şekil 4.1. API gecikme yüzdelikleri (p50, p95, p99) ve SLO hedefi (120 istek, SQLite WAL)",
        "Şekil 4.2. Eşzamanlılık kanıtı: aynı slota yönlendirilen 20 paralel rezervasyon isteği",
        "Şekil 4.3. Yerel yük testi iş yükü dağılımı (okuma, yeni yazma ve idempotent tekrar oynatma)",
        "Şekil 4.4. Ağ tekrarı karşılaştırması: Idempotency-Key olmadan ve varken yanıt dağılımı",
        "Şekil 4.5. Görev başına ortalama işlem süresi (50 yineleme, yerel ASGI)",
    ]:
        p = doc.add_paragraph(f)
        p.paragraph_format.space_after = Pt(3)

    # ==================== PAGE vii: KISALTMALAR ====================
    add_h1(doc, "KISALTMALAR VE SİMGELER")
    add_styled_table(
        doc,
        ["Kısaltma / Simge", "Açıklama"],
        [
            ["API", "Application Programming Interface (Uygulama Programlama Arayüzü)"],
            ["ASGI", "Asynchronous Server Gateway Interface"],
            ["CI/CD", "Continuous Integration / Continuous Delivery (Sürekli Entegrasyon / Teslim)"],
            ["HTTP", "Hypertext Transfer Protocol"],
            ["IDOR", "Insecure Direct Object Reference (Güvensiz Doğrudan Nesne Referansı)"],
            ["JSON", "JavaScript Object Notation"],
            ["OWASP", "Open Worldwide Application Security Project"],
            ["p50 / p95 / p99", "50., 95. ve 99. yüzdelik gecikme değerleri (milisaniye, ms)"],
            ["RBAC", "Role-Based Access Control (Rol Tabanlı Erişim Denetimi)"],
            ["REST", "Representational State Transfer"],
            ["SLI / SLO", "Service Level Indicator / Service Level Objective (Hizmet Düzeyi Göstergesi / Hedefi)"],
            ["SQL", "Structured Query Language"],
            ["TOCTOU", "Time-of-Check to Time-of-Use (Kontrol ile Kullanım Arası Yarış Durumu)"],
            ["UTC", "Coordinated Universal Time (Eşgüdümlü Evrensel Zaman)"],
            ["WAL", "Write-Ahead Logging (Önceden Yazma Günlüğü)"],
            ["WCAG", "Web Content Accessibility Guidelines (Web İçeriği Erişilebilirlik Yönergeleri)"],
            ["WIP", "Work In Progress (Devam Eden İş Miktarı)"],
        ],
        col_widths=[3.6, 12.4],
    )

    # ==================== PAGE viii: GEREKSINIM, KANIT VE KATKI DIZINI ====================
    add_h1(doc, "GEREKSİNİM, KANIT VE KATKI DİZİNİ")
    add_p(
        doc,
        "Aşağıdaki dizin, submission_support/Evidence_Index.csv dosyası ve ders yönergesi "
        "4.6–4.19 maddeleri ile birebir tutarlıdır. Tamamlanmamış Üye B maddeleri açıkça işaretlenmiştir.",
        space_after=6,
    )
    _, ev_rows = load_csv_rows(SUPPORT_DIR / "Evidence_Index.csv")
    compact_ev = [[f"{r[0]} ({r[1]})", f"{r[2]}: {r[4]}", f"{r[5]} | {r[7]} | {r[9]}"] for r in ev_rows]
    add_styled_table(
        doc,
        ["Madde / Hafta", "Konu ve Proje Örneği", "Doğrulanabilir Kanıt / Durum / Sorumlu"],
        compact_ev,
        col_widths=[2.9, 6.2, 6.9],
    )

    # ==================== SECTION 2: MAIN BODY (Arabic numerals) ====================
    s2 = doc.add_section(WD_SECTION.NEW_PAGE)
    s2.page_width = Cm(21.0)
    s2.page_height = Cm(29.7)
    s2.top_margin = Cm(2.5)
    s2.bottom_margin = Cm(2.5)
    s2.left_margin = Cm(2.5)
    s2.right_margin = Cm(2.5)
    s2.different_first_page_header_footer = False
    s2.header.is_linked_to_previous = False
    s2.footer.is_linked_to_previous = False
    set_section_page_numbering(s2, fmt="decimal", start=1)

    p_hdr = s2.header.paragraphs[0]
    p_hdr.text = "Cem Ali Akgül / Halil Baran AKBULUT | Ders Projesi | Mersin Üniversitesi | 2026–2027"
    p_hdr.alignment = WD_ALIGN_PARAGRAPH.LEFT
    for r in p_hdr.runs:
        r.font.name = "Times New Roman"
        r.font.size = Pt(9.5)
    p_ftr2 = s2.footer.paragraphs[0]
    p_ftr2.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    add_page_number_field(p_ftr2, fmt="decimal")

    # ==================== 1. GIRIS (NO subheadings, NO figures, NO tables!) ====================
    add_h1(doc, "1. GİRİŞ", page_break=False)
    add_p(
        doc,
        "Üniversite yerleşkelerinde laboratuvarlar, sessiz çalışma odaları ve taşınabilir ölçüm veya "
        "sunum ekipmanları sınırlı sayıdaki ortak kaynaklardır. Bu kaynakların e-posta, mesajlaşma "
        "grupları veya basit çizelgelerle yönetilmesi üç somut mühendislik sorununa yol açmaktadır: "
        "birincisi, aynı zaman dilimine birden fazla kullanıcının çakışan biçimde atanması; ikincisi, "
        "zayıf ağ bağlantısı altında kullanıcının gönder düğmesine tekrar basması sonucu mükerrer "
        "kayıt oluşması; üçüncüsü ise iptal, giriş (check-in), süre aşımı ve performans davranışına "
        "ilişkin denetlenebilir kanıt eksikliğidir. Yalnızca mutlu senaryoda çalışan bir arayüz "
        "prototipi ile eşzamanlılık, idempotentlik, gözlemlenebilirlik ve geriye dönük uyumlu "
        "evrim garantisi sunan güvenilir bir sistem arasında belirgin bir nitelik farkı bulunur.",
    )
    add_p(
        doc,
        "Bu projenin amacı, sade ve herkes tarafından hızla anlaşılabilen LabReserve kampüs oda ve "
        "ekipman rezervasyon sistemi üzerinden Yazılım Mühendisliği (1555032) dersinin 14 haftalık "
        "müfredatındaki kavram, model, yöntem ve doğrulama pratiklerini somut kanıtlarla "
        "göstermektir. Projenin kapsamı; kaynakların listelenmesi, zaman aralığı kurallarını "
        "denetleyen rezervasyon oluşturma, iptal ve check-in durum geçişleri, atomik eşzamanlılık "
        "koruması, Idempotency-Key yönetimi, v001->v002 şema geçişi, yapılandırılmış günlükler, "
        "metrikler ve yerel yük testini kapsar. Gerçek kurum tekil oturum açma (SSO) entegrasyonu, "
        "ücretli bulut dağıtımı ve gerçek SMTP/SMS bildirim gönderimi kapsam dışı bırakılmıştır. "
        "Başarı ölçütleri; çekirdek birim ve entegrasyon testlerinin geçmesi, 20 paralel istek "
        "altında çift rezervasyon oluşmaması, 120 istekli yerel iş yükünde 0,99 üzeri erişilebilirlik "
        "ve 200 ms altı p95 gecikme hedefinin doğrulanmasıdır.",
    )
    add_p(
        doc,
        "Çalışma iki kişilik ekip hâlinde yürütülmektedir. Üye A; katmanlı çekirdek mimariyi, "
        "SQLite WAL veritabanı ve migration yapısını, eşzamanlılık ve idempotency mekanizmalarını, "
        "saat soyutlamasını, günlük/metrik altyapısını, yerel yük testini ve Git dal/çakışma "
        "kanıtını gerçekleştirmiştir. Üye B ise kimlik doğrulama, rol tabanlı yetkilendirme (RBAC), "
        "sahiplik/IDOR denetimi, erişilebilir web arayüzü, özellik tabanlı/mutasyon testleri ve "
        "GitHub Actions sürekli entegrasyon hattından sorumludur. Raporun ikinci bölümünde ilgili "
        "teknik kaynaklar sentezlenmiş, üçüncü bölümde gereksinimler, modeller, tasarım kararları ve "
        "yeniden çalıştırma yöntemi açıklanmış, dördüncü bölümde gerçek test/ölçüm bulguları ve "
        "sınırlılıklar tartışılmış, beşinci bölümde ise sonuç ve sonraki adımlar özetlenmiştir.",
    )

    # ==================== 2. KAYNAK ARASTIRMASI ====================
    add_h1(doc, "2. KAYNAK ARAŞTIRMASI")
    add_h2(doc, "2.1. İlgili çalışmalar ve temel kavramlar")
    add_p(
        doc,
        "Güvenilir yazılım sistemlerinin tasarımı; yalnızca işlevsel doğruluğu değil, eşzamanlılık "
        "denetimi, gözlemlenebilirlik, güvenlik ve kontrollü evrimi birlikte ele almayı gerektirir. "
        "Sommerville (2016), yazılım yaşam döngüsü boyunca gereksinimlerin gözlenebilir biçimde "
        "ifade edilmesini ve doğrulama/geçerleme adımlarının ayrı tutulmasını vurgular. Mimari "
        "ölçekte Bass, Clements ve Kazman (2021), kalite niteliklerinin (performans, değiştirilebilirlik, "
        "güvenilirlik) kod yazıldıktan sonra eklenemeyeceğini, modül ve çalışma zamanı sınırlarıyla "
        "baştan tasarlanması gerektiğini ortaya koyar.",
    )
    add_p(
        doc,
        "Veri yoğun sistemlerde çakışma ve ağ belirsizliği açısından Kleppmann (2017), kontrol et ve "
        "sonra yaz (check-then-act / TOCTOU) kalıbının yarış durumlarına (race condition) açık "
        "olduğunu; atomik işlem sınırları ve idempotent istek anahtarlarının tekrarlanan yazma "
        "isteklerinde çift kayıt riskini azalttığını açıklar. Gözlemlenebilirlik ve hizmet "
        "güvenilirliği konusunda Beyer, Jones, Petoff ve Murphy (2016), ortalama gecikme yerine "
        "yüzdelik gecikmelerin (p50, p95, p99) ve kullanıcıya verilen sözü ölçen SLI/SLO tanımlarının "
        "kullanılmasını önerir. Güvenlik ve erişilebilirlik boyutlarında ise OWASP (t.y.) Web Security "
        "Testing Guide, sahiplik denetimi ve girdi doğrulamanın güvenilir sunucu sınırında "
        "uygulanmasını şart koşarken; W3C (2023) WCAG 2.2 yönergesi klavye erişimi, anlaşılır durum "
        "bildirimleri ve kontrast ölçütlerini tanımlar.",
    )
    add_caption(doc, "Tablo 2.1. İlgili çalışmaların ve teknik belgelerin karşılaştırılması")
    add_styled_table(
        doc,
        ["Kaynak", "Temel Yöntem / Bulgu", "Sınır", "LabReserve Kararına Etkisi"],
        [
            ["Sommerville (2016)", "Yaşam döngüsü, gereksinim izlenebilirliği ve test katmanları", "Genel çerçevedir; somut araç seçimi sunmaz", "Normal/sınır/hata kabul ölçütleri ve Evidence_Index eşlemesi"],
            ["Bass ve ark. (2021)", "Mimari görünümler ve kalite nitelikleri için tasarım kararları", "Küçük yerel sistemlerde aşırı mimari yük riski", "Basit katmanlı monolit (domain/repo/service/api)"],
            ["Kleppmann (2017)", "İşlem yalıtımı, TOCTOU önleme ve idempotency", "Dağıtık konsensüs tek düğümlü SQLite için fazladır", "SQLite BEGIN IMMEDIATE ve Idempotency-Key tablosu"],
            ["Beyer ve ark. (2016)", "SLI/SLO tanımı ve yüzdelik gecikme (p50/p95/p99)", "Büyük ölçekli Google altyapısına odaklanır", "Yerel /metrics ucu, p50/p95/p99 ve JSON log"],
            ["OWASP (t.y.)", "Güven sınırı, RBAC ve IDOR doğrulama rehberi", "İş mantığına özgü kuralları geliştirici tanımlar", "Üye B dalında sahiplik ve yetki denetimi planı"],
            ["W3C (2023)", "WCAG 2.2 erişilebilirlik ilkeleri", "Otomatik testler tüm kullanıcı deneyimini ölçmez", "UI tasarımında klavye/ARIA ve 4 durum kuralı"],
        ],
        col_widths=[3.2, 4.7, 3.9, 4.2],
    )

    add_h2(doc, "2.2. Sentez ve proje kararlarına etkisi")
    add_p(
        doc,
        "İncelenen kaynaklar, küçük ölçekli ancak yüksek güvenilirlik gerektiren bir sistemde "
        "mikroservis gibi gereksiz dağıtık karmaşıklıktan kaçınıp modüler monolit mimari seçilmesini "
        "desteklemektedir. Özellikle SQLite WAL kipinde BEGIN IMMEDIATE yazma kilidi ile "
        "Idempotency-Key saklama katmanının birleşimi, harici veritabanı kurulumu olmadan "
        "Kleppmann (2017) tarafından tanımlanan TOCTOU ve tekrar oynatma risklerini pratik biçimde "
        "engeller. Ortalama gecikme yerine p50/p95/p99 ölçümü ve korelasyon kimlikli günlükler ise "
        "Beyer ve ark. (2016) yaklaşımının ders ölçeğine uyarlanmış somut karşılığıdır.",
    )

    # ==================== 3. MATERYAL VE YONTEM ====================
    add_h1(doc, "3. MATERYAL VE YÖNTEM")
    add_h2(doc, "3.1. Gereksinimler, materyaller ve çalışma ortamı")
    add_p(
        doc,
        "LabReserve'ün temel problemi; öğrenci, laboratuvar sorumlusu ve sistem yöneticisi paydaşları "
        "arasındaki çakışan kaynak taleplerini şeffaf, denetlenebilir ve yeniden üretilebilir bir "
        "kuralla yönetmektir. Çalışan kod ile güvenilir sistem arasındaki fark proje bağlamında "
        "şöyle tanımlanmıştır: basit bir INSERT sorgusu tek kullanıcılı denemede çalışır, ancak "
        "aynı milisaniyede gelen 20 istekte çift rezervasyon üreterek sistemin temel kuralını bozar.",
    )
    add_caption(doc, "Tablo 3.1. Çalışma ortamı, araç sürümleri ve kullanım rolleri")
    add_styled_table(
        doc,
        ["Bileşen", "Sürüm / Ayar", "Kaynak / Kullanım"],
        [
            ["Python", "3.12.10 (Windows)", "Uygulama, test ve ölçüm betikleri"],
            ["FastAPI / Uvicorn", "0.168.0 / 0.55.0", "REST API ve OpenAPI/Swagger arayüzü"],
            ["Pydantic", "2.14.4", "İstek şema ve tip doğrulaması"],
            ["SQLite 3", "WAL kipi, foreign_keys=ON", "Gömülü ilişkisel veritabanı (sıfır kurulum)"],
            ["HTTPX", "0.29.0 (ASGITransport)", "Yerel yük testi istemcisi"],
            ["Pytest / Ruff", "9.2.0 / 0.13.3", "Otomatik test ve statik kod denetimi"],
            ["Matplotlib", "3.11.2", "Gerçek ölçüm verilerinden rapor grafikleri"],
            ["Git", "2.54.0.windows.1", "Dal, çakışma çözümü ve etiketleme (GitHub)"],
        ],
        col_widths=[4.0, 4.8, 7.2],
    )
    add_caption(doc, "Tablo 3.2. Temel gereksinimler ve gözlenebilir kabul ölçütleri (Hafta 2)")
    add_styled_table(
        doc,
        ["Kimlik", "Gereksinim (Öncelik)", "Normal / Sınır / Hata Kabul Ölçütü", "Durum"],
        [
            ["REQ-01", "Zaman aralığı doğrulama (Yüksek)", "Geçerli [start, end) kabul; start>=end veya geçmiş zaman 422", "Doğrulandı"],
            ["REQ-02", "Çakışma engelleme (Kritik)", "Bitişik [10:00,11:00) ve [11:00,12:00) kabul; kesişen ikinci istek 409", "Doğrulandı"],
            ["REQ-03", "Eşzamanlı çift kayıt yasağı (Kritik)", "Aynı slota 20 paralel istekte tam 1 adet 201 ve 19 adet 409", "Doğrulandı"],
            ["REQ-04", "Idempotent oluşturma (Yüksek)", "Aynı anahtar+gövde: replay=true; aynı anahtar+farklı gövde: 409", "Doğrulandı"],
            ["REQ-05", "Aktif rezervasyon sınırı (Orta)", "Varsayılan en fazla 3 aktif kayıt (env ile ayarlanabilir)", "Doğrulandı"],
            ["REQ-06", "Otomatik süre dolumu (Orta)", "ENABLE_AUTO_EXPIRE=true iken geçmiş confirmed kayıt expired olur", "Doğrulandı"],
            ["REQ-07", "RBAC ve IDOR koruması (Kritik)", "Öğrenci başkasının kaydını iptal edemez (403); admin edebilir", "Planlandı (Üye B)"],
            ["REQ-08", "Erişilebilir web arayüzü (Yüksek)", "Yükleniyor/boş/hata/başarı durumları ve klavye/ARIA uyumu", "Planlandı (Üye B)"],
            ["REQ-09", "Gözlemlenebilirlik & SLO (Yüksek)", "Erişilebilirlik>=0,99; p95<200 ms; JSON log + X-Correlation-ID", "Doğrulandı"],
            ["REQ-10", "Geriye dönük şema geçişi (Yüksek)", "v001 satırları v002 geçişinde korunur; purpose varsayılan değer alır", "Doğrulandı"],
        ],
        col_widths=[1.7, 4.4, 7.1, 2.8],
    )

    add_h2(doc, "3.2. Tasarım, seçenekler ve uygulama")
    add_h3(doc, "3.2.1. Davranış, veri ve etkileşim modelleme (Hafta 3)")
    add_p(
        doc,
        "Sistemin veri modeli beş ana tablodan oluşur: users, resources, reservations, idempotency_keys "
        "ve audit_logs (app/migrations/v001_initial.sql). Rezervasyon yaşam döngüsü dört durumlu bir "
        "sonlu durum makinesiyle (confirmed, checked_in, cancelled, expired) modellenmiştir "
        "(app/domain.py). Yalnızca confirmed durumundan checked_in, cancelled veya expired durumuna "
        "geçişe izin verilir; son durumlardan (cancelled, expired, checked_in) geri dönüş 409 "
        "INVALID_STATE_TRANSITION hatasıyla engellenir. Ayrıntılı Mermaid bileşen, durum ve sıra "
        "diyagramları docs/architecture_and_traceability.md dosyasında yer almaktadır.",
    )
    if (FIG_DIR / "fig_architecture.png").exists():
        add_figure(
            doc,
            FIG_DIR / "fig_architecture.png",
            "Şekil 3.1. LabReserve katmanlı bileşen mimarisi (Hafta 5 ve Hafta 6).",
            width_cm=15.0,
        )
    if (FIG_DIR / "fig_state_machine.png").exists():
        add_figure(
            doc,
            FIG_DIR / "fig_state_machine.png",
            "Şekil 3.2. Rezervasyon sonlu durum makinesi (Hafta 3).",
            width_cm=14.0,
        )
    add_h3(doc, "3.2.2. Süreç, planlama ve iş bölümü (Hafta 4)")
    add_p(
        doc,
        "Proje 20 Aralık 2026 tarihinde başlatılmış ve Final tesliminden (13 Ocak 2027) önce 10 günlük "
        "güvenlik tamponu bırakacak biçimde 2 haftalık yinelemeli bir plana oturtulmuştur. Küçük ekip "
        "nedeniyle aynı anda yürütülen iş miktarı (WIP) üye başına en fazla 2 görevle sınırlandırılmış; "
        "en yüksek teknik risk olan eşzamanlılık/idempotency ve şema geçişi ilk yinelemeye alınmıştır.",
    )
    add_caption(doc, "Tablo 3.3. İki haftalık yinelemeli plan, WIP sınırları ve darboğaz analizi (Hafta 4)")
    add_styled_table(
        doc,
        ["Dönem / Aşama", "Sorumlu", "Ana Çıktılar", "Beklenen Darboğaz / Risk ve Önlem"],
        [
            ["Gün 1–3 (Yineleme 1)", "Üye A", "DB, v001/v002 migration, domain/service, API, Git", "TOCTOU yarışı; ilk günde barrier testiyle doğrulandı"],
            ["Gün 4–7 (Yineleme 2)", "Üye B", "Auth/RBAC/IDOR, web UI (4 durum), hypothesis/CI", "İki üye arası entegrasyon; ayrı branch + PR ile yönetilir"],
            ["Gün 8–12 (Rapor)", "Üye A + B", "40+ sayfa rapor, ekran görüntüleri, CSV doğrulama", "İçerik eksikliği; Evidence_Index.csv ile haftalık takip"],
            ["Gün 13–14 (Teslim)", "Üye A + B", "60+ dk 1080p video, ZIP paketleme, gizli pencere testi", "Bozuk bağlantı/eksik dosya; package_submission.py + kontrol"],
        ],
        col_widths=[3.1, 1.9, 5.4, 5.6],
    )
    add_caption(doc, "Tablo 3.4. Mimari ve tasarım alternatiflerinin karşılaştırılması (Hafta 5–6)")
    add_styled_table(
        doc,
        ["Karar Alanı", "Seçilen Yaklaşım", "Elenen Alternatif", "Gerekçe"],
        [
            ["Mimari stil", "Katmanlı modüler monolit", "Mikroservis", "2 kişi/2 hafta için ağ ve dağıtım yükü gereksiz"],
            ["Veritabanı", "SQLite 3 (WAL + BEGIN IMMEDIATE)", "PostgreSQL / Docker", "Değerlendiricinin sıfır kurulumla çalıştırabilmesi"],
            ["Zaman bağımlılığı", "Clock arayüzü (System/FixedClock)", "Doğrudan datetime.now()", "Flaky testleri önleme ve deterministik auto-expire"],
            ["Çakışma denetimi", "Atomik transaction + yarım-açık [a,b)", "Uygulama içi check-then-act", "TOCTOU çift rezervasyon riskini tamamen kaldırma"],
            ["Tekrarlanan istek", "Idempotency-Key + SHA-256 hash", "Yalnızca istemci butonu kilidi", "Ağ kopması ve API istemci tekrarlarına karşı sunucu garantisi"],
        ],
        col_widths=[3.0, 4.3, 3.8, 4.9],
    )
    add_h3(doc, "3.2.3. Modülerlik, arayüzler ve gereksinim değişim etkisi (Hafta 5)")
    add_p(
        doc,
        "Çekirdek uygulama app/domain.py (saf iş kuralları), app/repository.py (SQLite veri erişimi), "
        "app/service.py (işlem sınırı ve idempotency koordinasyonu), app/clock.py (saat soyutlaması) "
        "ve app/main.py (HTTP adaptörü) modüllerine ayrılmıştır. Bu ayrım sayesinde örneğin "
        "'kullanıcı başına maksimum aktif rezervasyon sınırı' değiştirildiğinde domain, repository "
        "ve HTTP şemalarına dokunulmadan yalnızca app/config.py üzerinden (LABRESERVE_MAX_ACTIVE_PER_USER) "
        "davranış güncellenebilmektedir. Gereksiz soyutlamadan kaçınılmış, ORM katmanı yerine açık "
        "SQL sorguları tercih edilmiştir.",
    )
    add_h3(doc, "3.2.4. Eşzamanlılık, zaman aşımı ve idempotentlik (Hafta 6)")
    add_p(
        doc,
        "Dağıtık sistemlerde istemci tarafında oluşan bir zaman aşımı (timeout), işlemin sunucuda "
        "başarısız olduğu anlamına gelmez; sonuç bilinmiyor durumundadır. İstemci güvenli biçimde "
        "yeniden deneme yapabilsin diye POST /api/v1/reservations ucu Idempotency-Key başlığını "
        "destekler. Aynı anahtar ve aynı SHA-256 gövde özetiyle gelen tekrar istekler yeni kayıt "
        "açmadan önceki 201 yanıtını X-Idempotent-Replay: true başlığıyla döndürür; aynı anahtarın "
        "farklı bir gövdeyle kullanılması ise 409 IDEMPOTENCY_KEY_REUSE ile reddedilir.",
    )
    add_h3(doc, "3.2.5. Sürüm yönetimi ve ekip içi çakışma (Hafta 7)")
    add_p(
        doc,
        "Kod tabanı GitHub üzerinde (https://github.com/LocalinTheEngineer/LabReserve) tutulmaktadır. "
        "Doğrulanmış çekirdek sürüm v0.2.0-core etiketiyle sabitlenmiştir. Paralel politika "
        "güncellemesi sırasında app/config.py dosyasında oluşan gerçek metinsel çakışma ve davranışsal "
        "çelişki 4.2 bölümünde ayrıntılı olarak incelenmiştir.",
    )
    add_h3(doc, "3.2.6. Güvenlik, otomasyon ve bakım tasarımı (Hafta 9, 10 ve 12)")
    add_p(
        doc,
        "Güvenlik (Hafta 9) kapsamında korunacak temel varlıklar kullanıcı rezervasyon kayıtları ve "
        "kaynak uygunluk bütünlüğüdür. Girdi doğrulaması Pydantic ve domain.py katmanında sunucu "
        "sınırında uygulanmakta, durum değiştiren işlemler audit_logs tablosuna kaydedilmektedir. "
        "Kimlik doğrulama, RBAC ve IDOR sahiplik denetimi Üye B'nin dalına atanmıştır. Otomasyon "
        "(Hafta 10) açısından ENABLE_AUTO_EXPIRE ve ENABLE_PURPOSE_FIELD özellik bayrakları "
        "uygulanmış; GitHub Actions CI akışı Üye B'ye bırakılmıştır. Bakım ve evrim (Hafta 12) "
        "kapsamında v001_initial.sql üzerine mevcut satırları bozmadan purpose ve checked_in_at "
        "alanlarını ekleyen v002_add_purpose_and_checkin.sql geçişi geliştirilmiş ve rollback "
        "koşulları docs/schema_migration_notes.md dosyasında belgelenmiştir.",
    )
    add_caption(doc, "Tablo 3.5. Özellik bayrakları, teslim geçiş ölçütleri ve geri alma kararları (Hafta 10)")
    add_styled_table(
        doc,
        ["Mekanizma", "Mevcut Değer / Kural", "Risk Azaltma / Geri Alma (Rollback) Etkisi"],
        [
            ["ENABLE_AUTO_EXPIRE", "true (env değişkeni)", "Beklenmeyen süre dolumu hatasında anında false yapılır"],
            ["ENABLE_PURPOSE_FIELD", "true (env değişkeni)", "v002 sonrası sorun çıkarsa alan yazma davranışı kapatılır"],
            ["Geçiş ölçütü (Yerel)", "pytest 6/6 + ruff 0 hata + race 1/19", "Hatalı sürüm v0.2.0-core gibi etiketlenmeden durdurulur"],
            ["Etiketleme", "v0.2.0-core (annotated tag)", "Test edilen kaynak kod durumu doğrudan teslim sürümüne bağlanır"],
        ],
        col_widths=[4.0, 4.4, 7.6],
    )
    add_caption(doc, "Tablo 3.6. Teknik borç, bakım öncelikleri ve özellik kaldırma planı (Hafta 12)")
    add_styled_table(
        doc,
        ["Teknik Borç / Konu", "Öncelik", "Somut Etki ve Planlanan İyileştirme"],
        [
            ["Kimlik doğrulama eksikliği (çekirdek dal)", "Kritik", "Üye B dalında şifre hash + RBAC + IDOR koruması eklenecek"],
            ["Tek dosyalı SQLite yazma kilidi", "Orta", "Çok sunuculu dağıtım gerekirse PostgreSQL + row-level lock geçişi"],
            ["Süreç içi bellek içi metrikler", "Düşük", "Uygulama yeniden başlayınca sıfırlanır; Prometheus/OpenTelemetry önerilir"],
            ["Eski alan/uç kaldırma (deprecation)", "Düşük", "Gelecekteki v2 API değişikliğinde en az 1 dönem uyarı başlığı + geri dönüş planı"],
        ],
        col_widths=[5.4, 2.0, 8.6],
    )

    add_h2(doc, "3.3. Yeniden çalıştırma ve değerlendirme yöntemi")
    add_p(
        doc,
        "Çalışmanın bağımsız olarak yeniden çalıştırılması için gereken tüm adımlar README.txt "
        "dosyasında özetlenmiştir. Temel doğrulama komutları aşağıda verilmiştir:",
    )
    add_code_block(
        doc,
        "pytest -v                           # 6 cekirdek test (domain, idempotency, migration)\n"
        "python scripts/concurrency_demo.py  # 20 paralel istek yarisi kaniti\n"
        "python scripts/load_test.py         # 120 istek yerel yuk testi -> data/benchmark_results.json\n"
        "python scripts/generate_figures.py  # Gercek olcum verilerinden PNG grafik uretimi\n"
        "ruff check app scripts tests        # Statik kod kalite denetimi",
    )
    add_p(
        doc,
        "Değerlendirme ölçütleri; deterministik testler (FixedClock kullanılarak zamana bağlı "
        "kararsız testlerin önlenmesi), thread barrier ile gerçek eşzamanlı yarış testi ve "
        "httpx.ASGITransport üzerinden 120 istekli yerel iş yükünde (40 okuma, 40 yeni yazma, "
        "40 idempotent tekrar oynatma) ölçülen p50/p95/p99 gecikme ve erişilebilirlik oranıdır. "
        "Tüm ölçümler yerel süreç içi ASGI ortamında alınmış olup gerçek ağ/WAN gecikmesi içermez.",
    )

    # ==================== 4. BULGULAR VE TARTISMA ====================
    add_h1(doc, "4. BULGULAR VE TARTIŞMA")
    add_h2(doc, "4.1. Gerçekleşen çıktı ve değerlendirme sonuçları")
    add_caption(doc, "Tablo 4.1. Hedefler ve doğrulanan gerçek sonuçlar")
    add_styled_table(
        doc,
        ["Ölçüt / Hedef", "Gerçek Sonuç", "Kanıt Dosyası", "Yorum"],
        [
            ["Çekirdek test paketi", "6 / 6 geçti (0,50 s)", "tests/test_core_reliability.py", "Karşılandı"],
            ["Eşzamanlı çift kayıt engeli (20 paralel)", "1 adet 201, 19 adet 409", "scripts/concurrency_demo.py", "Karşılandı"],
            ["Erişilebilirlik (SLO >= 0,99)", f"{avail:.2f} (120/120 sağlıklı)", "data/benchmark_results.json", "Karşılandı"],
            ["p50 / p95 / p99 gecikme (SLO p95 < 200 ms)", f"{lat['p50']} / {lat['p95']} / {lat['p99']} ms", "data/benchmark_results.json", "Karşılandı (yerel)"],
            ["Idempotent replay sayısı (40 tekrar)", "40 replay, 0 çift kayıt", "data/benchmark_results.json", "Karşılandı"],
            ["v001 -> v002 şema geçişi", "Eski satır korundu, varsayılan atandı", "test_backward_compatible_v1_to_v2_migration", "Karşılandı"],
            ["Statik kod analizi (ruff)", "0 hata (All checks passed)", "ruff check app scripts tests", "Karşılandı"],
        ],
        col_widths=[4.6, 3.8, 4.8, 2.8],
    )

    if (FIG_DIR / "fig_latency_percentiles.png").exists():
        add_figure(
            doc,
            FIG_DIR / "fig_latency_percentiles.png",
            "Şekil 4.1. API gecikme yüzdelikleri (p50, p95, p99) ve SLO hedefi (120 istek, SQLite WAL).",
        )
    if (FIG_DIR / "fig_concurrency_proof.png").exists():
        add_figure(
            doc,
            FIG_DIR / "fig_concurrency_proof.png",
            "Şekil 4.2. Eşzamanlılık kanıtı: aynı slota yönlendirilen 20 paralel rezervasyon isteği.",
        )
    if (FIG_DIR / "fig_workload_breakdown.png").exists():
        add_figure(
            doc,
            FIG_DIR / "fig_workload_breakdown.png",
            "Şekil 4.3. Yerel yük testi iş yükü dağılımı (40 okuma, 40 yeni yazma, 40 idempotent tekrar oynatma).",
        )

    add_caption(doc, "Tablo 4.2. Ağ tekrarı karşılaştırması: Idempotency-Key etkisi (10 ardışık deneme)")
    add_styled_table(
        doc,
        ["Mod", "201 Yanıt", "409 Yanıt", "Replay Sayısı", "DB Satır Sayısı", "Toplam Süre (ms)"],
        [
            [
                "Idempotency-Key YOK",
                str(retry["without_idempotency_key"]["status_counts"].get("201", 0)),
                str(retry["without_idempotency_key"]["status_counts"].get("409", 0)),
                str(retry["without_idempotency_key"]["idempotent_replays"]),
                str(retry["without_idempotency_key"]["reservations_created_in_db"]),
                str(retry["without_idempotency_key"]["total_elapsed_ms"]),
            ],
            [
                "Idempotency-Key VAR (+ backoff)",
                str(retry["with_idempotency_key"]["status_counts"].get("201", 0)),
                str(retry["with_idempotency_key"]["status_counts"].get("409", 0)),
                str(retry["with_idempotency_key"]["idempotent_replays"]),
                str(retry["with_idempotency_key"]["reservations_created_in_db"]),
                str(retry["with_idempotency_key"]["total_elapsed_ms"]),
            ],
        ],
        col_widths=[4.4, 2.0, 2.0, 2.4, 2.4, 2.8],
    )
    if (FIG_DIR / "fig_retry_comparison.png").exists():
        add_figure(
            doc,
            FIG_DIR / "fig_retry_comparison.png",
            "Şekil 4.4. Ağ tekrarı karşılaştırması: Idempotency-Key olmadan ve varken yanıt dağılımı.",
        )

    add_caption(doc, "Tablo 4.3. Görev başına yerel süre ve tepe bellek karşılaştırması (50 yineleme, Hafta 12)")
    add_styled_table(
        doc,
        ["Görev", "Yineleme", "Toplam (ms)", "Ortalama (ms/görev)", "Tepe Python Bellek (KB)"],
        [
            [t["task"], str(t["iterations"]), str(t["total_ms"]), str(t["avg_ms_per_task"]), str(t["peak_memory_kb"])]
            for t in resource["tasks"]
        ],
        col_widths=[5.6, 2.0, 2.5, 3.0, 2.9],
    )
    add_p(
        doc,
        "Not: GET /api/v1/resources ölçümündeki yüksek tepe bellek (1061,81 KB) ilk ASGI "
        "ısınma (warmup) tahsisini içerir. Dayanıksız çevresel veya karbon iddialarından kaçınılmış; "
        "yalnızca tracemalloc ile ölçülen ham yerel süre ve bellek değerleri raporlanmıştır.",
        space_after=6,
    )
    if (FIG_DIR / "fig_resource_comparison.png").exists():
        add_figure(
            doc,
            FIG_DIR / "fig_resource_comparison.png",
            "Şekil 4.5. Görev başına ortalama işlem süresi (50 yineleme, yerel ASGI).",
        )

    add_caption(doc, "Tablo 4.4. SLI/SLO ve eyleme dönük uyarı kuralları (Hafta 11)")
    add_styled_table(
        doc,
        ["Gösterge (SLI)", "Hedef (SLO)", "Uyarı Eşiği ve İlk Müdahale"],
        [
            ["Sağlıklı yanıt oranı (5xx dışı)", ">= 0,99", "< 0,99 (5 dk): X-Correlation-ID ile hata günlüğünü incele, gerekirse son commit'i geri al"],
            ["İstek gecikmesi (p95)", "< 200 ms", "> 200 ms (5 dk): SQLite yazma kilidi/WAL boyutunu ve retry trafiğini kontrol et"],
            ["Çakışma oranı (409)", "İzleme metriği", "Ani artışta aynı odaya aşırı istek/retry fırtınası şüphesiyle istemci backoff ayarını denetle"],
        ],
        col_widths=[4.4, 2.6, 9.0],
    )

    add_h2(doc, "4.2. Düzeltmeler, Git çakışması ve karşılaştırmalı tartışma")
    add_p(
        doc,
        "Hafta 7 kapsamında iki paralel dal aynı kural satırını farklı gerekçelerle değiştirdiğinde "
        "(feat/policy-defaults: adil kullanım için 2; main: sınav haftası esnekliği için 4) "
        "app/config.py üzerinde gerçek bir metinsel çakışma ve davranışsal çelişki meydana gelmiştir:",
    )
    add_code_block(
        doc,
        "<<<<<<< HEAD\n"
        "    max_active_reservations_per_user: int = int(  # Exam-week cap\n"
        '        os.getenv("LABRESERVE_MAX_ACTIVE_PER_USER", "4")\n'
        "=======\n"
        "    max_active_reservations_per_user: int = int(  # Strict fair-use cap\n"
        '        os.getenv("LABRESERVE_MAX_ACTIVE_PER_USER", "2")\n'
        ">>>>>>> feat/policy-defaults",
    )
    add_p(
        doc,
        "Çözümde varsayılan değer dengeli 3 olarak belirlenmiş ve ortam değişkeni üzerinden "
        "kod değişikliği gerektirmeden uyarlanabilme özelliği korunmuştur (commit d355830). "
        "Çözüm sonrası pytest -v yeniden çalıştırılarak (6/6 geçti, 0,50 s) davranışsal regresyon "
        "olmadığı doğrulanmıştır. Benzer biçimde yapay zekâ destekli geliştirme sürecinde (Hafta 13) "
        "üretilen her kod parçası doğrudan kabul edilmemiş; pytest, ruff, concurrency_demo.py ve "
        "load_test.py ile bağımsız olarak doğrulanarak submission_support/AI_Assistance.csv dosyasına "
        "işlenmiştir.",
    )
    add_caption(doc, "Tablo 4.5. Çift rezervasyon önleme kararının uçtan uca izlenebilirlik zinciri (Hafta 14)")
    add_styled_table(
        doc,
        ["Yaşam Döngüsü Aşaması", "Hafta", "Projedeki Somut Karşılık"],
        [
            ["İhtiyaç", "1", "İki kullanıcı aynı odaya veya ekipmana aynı anda atanamamalıdır"],
            ["Gereksinim", "2", "REQ-02 ve REQ-03: bitişik slot 201, kesişen ikinci istek 409"],
            ["Model", "3", "Sonlu durum makinesi ve Idempotency-Key sıra diyagramı"],
            ["Tasarım / Mimari", "5–6", "domain.py saf kural + db.py BEGIN IMMEDIATE + SHA-256 idempotency"],
            ["Doğrulama", "8", "test_core_reliability.py (6/6) ve concurrency_demo.py (1/19)"],
            ["İşletim / Ölçüm", "11", "load_test.py (p95=4,188 ms, erişilebilirlik=1,00, 40 replay)"],
            ["Evrim / Bakım", "12", "v002_add_purpose_and_checkin.sql geçişi mevcut kuralları korur"],
        ],
        col_widths=[3.6, 1.5, 10.9],
    )

    add_h2(doc, "4.3. Sınırlılıklar ve geçerlilik")
    add_bullet(
        doc,
        "Kimlik doğrulama, RBAC ve sahiplik/IDOR kontrolleri çekirdek dalda henüz uygulanmamıştır; "
        "POST /api/v1/reservations/{id}/cancel ucu Üye B'nin güvenlik dalında korunacaktır.",
        bold_prefix="Güvenlik sınırı: ",
    )
    add_bullet(
        doc,
        "Yerel yük testi süreç içi ASGI üzerinden ve tek makineli SQLite WAL ile yapılmıştır. "
        "Çoklu sunucu dağıtımı, gerçek TLS/TCP ağ gecikmesi ve büyük disk I/O kuyruğu bu ölçümde "
        "temsil edilmez.",
        bold_prefix="Dış geçerlilik sınırı: ",
    )
    add_bullet(
        doc,
        "Web arayüzü (WCAG/klavye/4 UI durumu), Hypothesis özellik tabanlı testleri, mutasyon "
        "testi ve GitHub Actions CI akışı henüz tamamlanmamıştır; Evidence_Index.csv içinde açıkça "
        "'Planlandi (Uye B)' olarak etiketlenmiştir.",
        bold_prefix="Eksik teslimler (taslak durumu): ",
    )

    # ==================== 5. SONUCLAR VE ONERILER ====================
    add_h1(doc, "5. SONUÇLAR VE ÖNERİLER")
    add_p(
        doc,
        "LabReserve'ün çekirdek sürümü (v0.2.0-core), giriş bölümünde tanımlanan temel güvenilirlik "
        "hedeflerini ölçülebilir kanıtlarla karşılamıştır: 6/6 çekirdek test geçmiş, 20 paralel "
        "istekte çift rezervasyon engellenmiş (1 adet 201, 19 adet 409), 120 istekli yerel iş yükünde "
        "erişilebilirlik 1,00 ve p95 gecikme 4,188 ms olarak gözlenmiştir. Ayrıca v001->v002 şema "
        "geçişi ve gerçek Git metinsel çakışma/davranışsal çelişki çözümü kayıt altına alınmıştır.",
    )
    add_p(
        doc,
        "Final teslimine (13 Ocak 2027) kadar öncelikli sonraki adımlar şunlardır: (1) Üye B'nin "
        "auth/RBAC/IDOR korumasını feat/auth-ui-ci dalında tamamlayıp PR incelemesiyle birleştirmesi, "
        "(2) erişilebilir HTML/CSS/JS arayüzünün 4 zorunlu UI durumuyla eklenmesi, (3) Hypothesis ve "
        "mutasyon testi çıktıları ile GitHub Actions CI hattının çalıştırılması, (4) her iki üyenin "
        "kendi sesiyle toplam 60+ dakikalık 1080p sunum kaydının alınması ve (5) teslim paketinin "
        "gizli pencerede indirilip doğrulanması.",
    )

    # ==================== KAYNAKLAR ====================
    add_h1(doc, "KAYNAKLAR")
    refs = [
        "Bass, L., Clements, P., & Kazman, R. (2021). Software architecture in practice (4th ed.). Addison-Wesley.",
        "Beyer, B., Jones, C., Petoff, J., & Murphy, N. R. (Eds.). (2016). Site reliability engineering: How Google runs production systems. O'Reilly Media. https://sre.google/sre-book/table-of-contents/",
        "FastAPI. (t.y.). FastAPI documentation. https://fastapi.tiangolo.com/",
        "Kleppmann, M. (2017). Designing data-intensive applications. O'Reilly Media.",
        "OWASP Foundation. (t.y.). OWASP Web Security Testing Guide. https://owasp.org/www-project-web-security-testing-guide/",
        "Sommerville, I. (2016). Software engineering (10th ed.). Pearson.",
        "SQLite Consortium. (t.y.). Write-ahead logging documentation. https://www.sqlite.org/wal.html",
        "World Wide Web Consortium (W3C). (2023). Web Content Accessibility Guidelines (WCAG) 2.2. https://www.w3.org/TR/WCAG22/",
    ]
    for ref in refs:
        p = doc.add_paragraph(ref)
        p.paragraph_format.left_indent = Cm(1.0)
        p.paragraph_format.first_line_indent = Cm(-1.0)
        p.paragraph_format.space_after = Pt(5)
        for r in p.runs:
            r.font.name = "Times New Roman"
            r.font.size = Pt(10.5)

    # ==================== EKLER ====================
    add_h1(doc, "EKLER")
    add_h2(doc, "Ek A — Katkı, yapay zekâ yardımı ve kullanım hakları")
    add_p(
        doc,
        "Aşağıdaki özetler submission_support/AI_Assistance.csv ve submission_support/Assets_Rights.csv "
        "dosyalarıyla tutarlıdır. Tüm bağımlılıklar açık lisanslıdır; gizli anahtar, token veya "
        "kişisel öğrenci verisi pakete dâhil edilmemiştir.",
        space_after=4,
    )
    ai_hdr, ai_rows = load_csv_rows(SUPPORT_DIR / "AI_Assistance.csv")
    add_styled_table(
        doc,
        [ai_hdr[0], ai_hdr[2], ai_hdr[3], ai_hdr[5], ai_hdr[7]],
        [[r[0], r[2], r[3], r[5], r[7]] for r in ai_rows],
        col_widths=[2.0, 2.7, 4.1, 1.5, 5.7],
    )
    as_hdr, as_rows = load_csv_rows(SUPPORT_DIR / "Assets_Rights.csv")
    add_styled_table(
        doc,
        [as_hdr[0], as_hdr[1], as_hdr[4], as_hdr[7]],
        [[r[0], r[1], r[4], r[7]] for r in as_rows],
        col_widths=[5.0, 2.3, 3.3, 5.4],
    )

    add_h2(doc, "Ek B — Kayıt, yeniden çalıştırma ve ek kanıtlar")
    add_p(
        doc,
        "Sunum kaydı planı submission_support/Recording_Chapters.csv dosyasında 62 dakikalık ortak "
        "akış olarak yapılandırılmıştır (Üye A: 00:00:00–00:34:00, Üye B: 00:34:00–00:55:00, ortak "
        "kapanış: 00:55:00–01:02:00). Kayıt alındıktan sonra gerçek oturum tarihleri ve zaman "
        "damgaları güncellenecektir. Yeniden çalıştırma adımları README.txt içinde, Git dal/merge "
        "geçmişi ise docs/git_history_snapshot.txt ve docs/git_workflow_evidence.md dosyalarındadır.",
        space_after=4,
    )
    rc_hdr, rc_rows = load_csv_rows(SUPPORT_DIR / "Recording_Chapters.csv")
    add_styled_table(
        doc,
        ["Başlangıç", "Bitiş", "Konuşmacı", "Bölüm Başlığı", "Madde"],
        [[r[0], r[1], r[3], r[4], r[5]] for r in rc_rows],
        col_widths=[2.1, 2.1, 2.4, 6.8, 2.6],
    )

    doc.save(str(OUT_DOCX))
    print(f"Saved report DOCX to {OUT_DOCX}")


if __name__ == "__main__":
    main()
