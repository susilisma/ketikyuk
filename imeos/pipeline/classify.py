"""Topic classification and business-relevance scoring.

Rule-based on purpose: every tag must be explainable to a client ("matched
'cukai' in the title"). An LLM pass (summarize.py) can refine later, but the
index never depends on it.
"""
import re

# topic key -> (Chinese label, regex over title + subject + abstract)
# Mind substrings: "ahu" sits inside every "Tahun", "pajak" inside "Penerimaan Negara Bukan Pajak"
# (fees, not tax), "pekerja" inside "Pekerjaan Umum" (public works), and a bare "tarif" is
# mostly public-service fee schedules.
TOPICS = {
    "investment": ({"zh": "投资与营业许可", "en": "Investment & business licensing", "id": "Penanaman modal & perizinan berusaha"}, r"penanaman modal|investasi|perizinan berusaha|\boss\b|kbli|berbasis risiko|daftar bidang usaha|bidang usaha"),
    "tax": ({"zh": "税务", "en": "Tax", "id": "Perpajakan"}, r"(?<!bukan )pajak|pph|ppn|perpajakan|coretax|faktur|bea meterai|tax"),
    "customs": ({"zh": "海关与进出口", "en": "Customs & import/export", "id": "Kepabeanan & ekspor-impor"}, r"kepabeanan|bea masuk|bea keluar|tarif bea|impor|ekspor|pabean|harmonized|\bhs\b|kawasan berikat|tempat penimbunan|pelabuhan bebas|pengeluaran barang"),
    "excise_tobacco": ({"zh": "消费税·烟草/HPTL/电子烟", "en": "Excise · tobacco/HPTL/e-cigarettes", "id": "Cukai · tembakau/HPTL/rokok elektrik"}, r"(?<!bea dan )cukai|hasil tembakau|tembakau|rokok|hptl|pengolahan tembakau lainnya|rokok elektrik|vape|nikotin"),
    "trade": ({"zh": "贸易与流通", "en": "Trade & distribution", "id": "Perdagangan & distribusi"}, r"perdagangan|distribusi|waralaba|perdagangan melalui sistem elektronik|pmse|e-commerce|barang beredar|label"),
    "industry_sni": ({"zh": "工业与SNI标准", "en": "Industry & SNI standards", "id": "Perindustrian & SNI"}, r"perindustrian|industri|\bsni\b|standar nasional|tkdn|tingkat komponen dalam negeri|sertifikasi produk"),
    "halal": ({"zh": "清真认证", "en": "Halal", "id": "Halal"}, r"halal|bpjph|jaminan produk"),
    "health_bpom": ({"zh": "卫生/BPOM/产品注册", "en": "Health / BPOM / product registration", "id": "Kesehatan / BPOM / izin edar"}, r"kesehatan|obat|formularium|makanan|kosmetik|bpom|pangan olahan|kemasan pangan|keamanan pangan|label pangan|mutu pangan|izin edar|alat kesehatan|suplemen"),
    "labor": ({"zh": "劳动用工", "en": "Employment", "id": "Ketenagakerjaan"}, r"ketenagakerjaan|tenaga kerja|\bpekerja\b|upah|pesangon|perjanjian kerja|outsourcing|alih daya|pemutusan hubungan kerja|keselamatan dan kesehatan kerja"),
    "immigration_tka": ({"zh": "外籍劳工/签证/KITAS", "en": "Foreign workers / visas / KITAS", "id": "TKA / visa / KITAS"}, r"imigrasi|visa|izin tinggal|kitas|kitap|tenaga kerja asing|\btka\b|rptka"),
    "social_security": ({"zh": "社保BPJS", "en": "Social security (BPJS)", "id": "Jaminan sosial (BPJS)"}, r"jaminan sosial|bpjs|jaminan kesehatan|jaminan hari tua|jaminan pensiun|jaminan kecelakaan kerja|jaminan kehilangan pekerjaan"),
    "digital": ({"zh": "数字经济/数据/PSE", "en": "Digital economy / data / PSE", "id": "Ekonomi digital / data / PSE"}, r"sistem elektronik|data pribadi|telekomunikasi|informatika|digital|siber|pse\b|transaksi elektronik"),
    "finance": ({"zh": "金融/外汇/支付", "en": "Finance / FX / payments", "id": "Keuangan / valas / pembayaran"}, r"bank indonesia|otoritas jasa keuangan|valuta asing|devisa|pembayaran|perbankan|fintech|lembaga keuangan|devisa hasil ekspor"),
    "environment": ({"zh": "环境与AMDAL", "en": "Environment & AMDAL", "id": "Lingkungan & AMDAL"}, r"lingkungan hidup|amdal|limbah|emisi|persetujuan lingkungan|ukl-upl"),
    "land_zoning": ({"zh": "土地与空间规划", "en": "Land & spatial planning", "id": "Pertanahan & tata ruang"}, r"pertanahan|tata ruang|kkpr|hak guna|bangunan gedung|\bpbg\b"),
    "energy_mining": ({"zh": "能源与矿产", "en": "Energy & mining", "id": "Energi & pertambangan"}, r"\benergi|ketenagalistrikan|tenaga listrik|minyak dan gas|minyak bumi|gas bumi|\bmigas\b|pertambangan|(?<!air )\bmineral\b|batu ?bara|hilirisasi|smelter|panas bumi|bahan bakar|biodiesel|pembangkit"),
    "agri_fishery": ({"zh": "农业、渔业与检疫", "en": "Agriculture, fisheries & quarantine", "id": "Pertanian, perikanan & karantina"}, r"pertanian|hortikultura|perkebunan|peternakan|kesehatan hewan|karantina|perikanan|kelautan|\bbenih|pupuk|pestisida|pangan segar"),
    "transport_logistics": ({"zh": "交通与物流", "en": "Transport & logistics", "id": "Perhubungan & logistik"}, r"perhubungan|angkutan|pelayaran|kepelabuhanan|pelabuhan|penerbangan|bandar udara|kendaraan bermotor|perkeretaapian|logistik"),
    "company_law": ({"zh": "公司法与治理", "en": "Company law & governance", "id": "Hukum perusahaan & tata kelola"}, r"perseroan terbatas|badan hukum|pemilik manfaat|beneficial owner|notaris|\bahu\b"),
}
_TOPIC_RE = {k: re.compile(v[1], re.I) for k, v in TOPICS.items()}

# Weight per topic for the default "Chinese manufacturer / importer, tobacco-HPTL" profile.
# Employer-wide topics (labour, foreign workers, BPJS, company law) apply to every such company.
PROFILES = {
    "cn_hptl_importer": {
        "label": "中国电子烟/HPTL 企业（JOIWAY 类）",
        "weights": {"excise_tobacco": 5, "customs": 4, "investment": 3, "health_bpom": 3, "trade": 3,
                    "industry_sni": 2, "tax": 3, "halal": 2, "labor": 3, "immigration_tka": 3,
                    "social_security": 3, "digital": 2, "finance": 1, "environment": 2,
                    "land_zoning": 1, "company_law": 3, "energy_mining": 1, "agri_fishery": 1,
                    "transport_logistics": 2},
    },
    "cn_general_pma": {
        "label": "一般中资 PMA 企业",
        # halal 4: certification is mandatory in phases for food, cosmetics, drugs, chemicals and
        # consumer goods, so it binds a large share of Chinese makers; BPJPH issues its rules as
        # Peraturan/Keputusan Kepala, and at 2 even the list of products that must be certified scored 39
        "weights": {"investment": 5, "tax": 4, "customs": 4, "labor": 4, "immigration_tka": 4,
                    "social_security": 3, "industry_sni": 3, "trade": 3, "halal": 4, "health_bpom": 2,
                    "company_law": 3, "environment": 2, "land_zoning": 2, "digital": 2, "finance": 2,
                    "excise_tobacco": 1, "energy_mining": 3, "agri_fishery": 3, "transport_logistics": 3},
    },
}

LOW_VALUE = re.compile(
    # "anggaran" as a word and not "anggaran dasar": it used to match "pelanggaran" (violation), which
    # sank rules on excise and halal sanctions, and articles of association
    r"dana bagi hasil|dana alokasi|apbn|apbd|(?<!tahun )\banggaran\b(?! dasar)|organisasi dan tata kerja|struktur organisasi|"
    r"kedudukan protokoler|hibah daerah|tunjangan kinerja|pakaian dinas|barang milik negara|"
    # The issuer's own administration: filing, posts and ranks, civil servants, strategic plan, aid
    # schemes. Its name in such titles ("... di Lingkungan Kementerian Perdagangan") read as a trade,
    # labour or health rule, so these took alert slots and the daily OCR budget. Kept narrow: "uang
    # penghargaan masa kerja" is severance pay, "hibah" gifts can be customs or tax rules, and
    # "manajemen risiko" and "panitia" (P2K3) can be rules for companies.
    r"tata naskah|arsip|jabatan fungsional|kelas jabatan|peta jabatan|kompetensi teknis|kamus kompetensi|"
    r"uji kompetensi jabatan|rencana strategis|pelaksana tugas|pelaksana harian|kode etik dan kode perilaku|"
    r"disiplin pegawai|pegawai negeri|aparatur sipil|pegawai pemerintah dengan perjanjian kerja|tugas belajar|"
    r"pembentukan peraturan|satu data|pengawasan intern|pengendalian intern pemerintah|perjalanan dinas|"
    r"manajemen pengetahuan|konflik kepentingan|benturan kepentingan|zona integritas|reformasi birokrasi|"
    r"gratifikasi|layanan informasi publik|pemberian penghargaan|penghargaan (?:nasional|bagi|kepada|industri)|"
    r"bantuan pemerintah|standar biaya|belanja pegawai|peta proses bisnis|jaringan dokumentasi dan informasi hukum", re.I)


def classify(title, subject="", abstract=""):
    text = " ".join([title or "", subject or "", (abstract or "")[:3000]])
    topics = [k for k, rx in _TOPIC_RE.items() if rx.search(text)]
    return topics


def relevance(topics, form, title, profile=None):
    """Score for one profile, or with no profile the best of all of them: the site serves both
    e-cigarette importers and general foreign-owned companies."""
    if profile is None:
        return max(relevance(topics, form, title, p) for p in PROFILES)
    w = PROFILES[profile]["weights"]
    score = max([w.get(t, 0) for t in topics] or [0]) * 15 + min(len(topics), 4) * 5
    score += {"UU": 15, "PERPPU": 15, "PP": 12, "PERPRES": 10, "PMK": 10, "PERMENDAG": 10,
              "PERMENPERIN": 8, "PERBKPM": 10, "PERBPOM": 8, "PERMENAKER": 8}.get(form, 4)
    if LOW_VALUE.search(title or ""):
        score = min(score, 20)
    return min(score, 100)


if __name__ == "__main__":
    t = classify("Perubahan atas PMK Nomor 192/PMK.010/2021 tentang Tarif Cukai Hasil Tembakau berupa Rokok dan Hasil Pengolahan Tembakau Lainnya")
    print(t, relevance(t, "PMK", "tarif cukai"))
