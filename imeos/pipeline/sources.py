"""Source registry for Indonesia Regulatory Intelligence.

Two layers:
  1. BPK_JENIS  -- peraturan.bpk.go.id aggregates most central-government
     regulations with structured metadata (status, amend/revoke relations,
     PDF). This is the primary crawl backbone.
  2. MINISTRY_SOURCES -- ministry JDIH portals. Used for documents BPK lags on
     (new regulations, Keputusan, Surat Edaran) and as the authoritative copy
     for verification. Each entry carries `adapter`: "portal" means
     crawl_portals.py reads its listing daily; "bpk" means covered only through
     layer 1; "todo" means an adapter still has to be written; "na" means the
     portal did not answer from the crawl machine when last tried.
"""

# jenis id on peraturan.bpk.go.id -> (short form, issuing body key)
BPK_JENIS = {
    8: ("UU", "dpr_presiden"),
    9: ("PERPPU", "presiden"),
    10: ("PP", "presiden"),
    11: ("PERPRES", "presiden"),
    12: ("KEPPRES", "presiden"),
    13: ("INPRES", "presiden"),
    42: ("PMK", "kemenkeu"),
    66: ("KMK", "kemenkeu"),
    67: ("PERMENDAG", "kemendag"),
    68: ("KEPMENDAG", "kemendag"),
    69: ("PERMENPERIN", "kemenperin"),
    70: ("KEPMENPERIN", "kemenperin"),
    75: ("PERBKPM", "bkpm"),          # Kementerian Investasi/BKPM (until Oct 2024)
    280: ("PERBKPM", "bkpm"),         # Kementerian Investasi dan Hilirisasi/BKPM (from Oct 2024)
    105: ("PERMENAKER", "kemnaker"),
    217: ("KEPMENAKER", "kemnaker"),
    106: ("PERMENKOMINFO", "komdigi"),  # Kominfo (until Oct 2024)
    278: ("PERMENKOMDIGI", "komdigi"),  # Komunikasi dan Digital
    46: ("PERMENKUMHAM", "kemenkumham"),
    272: ("PERMENKUM", "kemenkumham"),  # Kementerian Hukum (from Oct 2024)
    289: ("PERMENIMIPAS", "imigrasi"),  # Imigrasi dan Pemasyarakatan
    182: ("PERMENKES", "kemenkes"),
    183: ("KEPMENKES", "kemenkes"),
    230: ("PERBPOM", "bpom"),
    199: ("PERBPOM", "bpom"),          # older "Peraturan Kepala BPOM"
    297: ("PERBPJPH", "bpjph"),
    195: ("PERBPJSKES", "bpjs"),
    196: ("PERBPJSTK", "bpjs"),
    267: ("PERBPJSTK", "bpjs"),
    78: ("PBI", "bi"),
    79: ("SEBI", "bi"),
    80: ("POJK", "ojk"),
    212: ("SEOJK", "ojk"),
    225: ("PERBSN", "bsn"),
    134: ("PERMENTAN", "kementan"),
    147: ("PERMENESDM", "esdm"),
    139: ("PERMENKKP", "kkp"),
    48: ("PERMENHUB", "kemenhub"),
    111: ("PERMENATRBPN", "atrbpn"),
    296: ("PERMENLH", "klh"),          # Lingkungan Hidup (from Oct 2024; KLHK before)
    292: ("PERMENHUT", "kemenhut"),    # Kehutanan (from Oct 2024)
    282: ("PERMENUMKM", "umkm"),
    208: ("PERMENKOEKON", "kemenko"),  # Coordinating Ministry for Economic Affairs
    89: ("PERKPPU", "kppu"),
    178: ("PERBPBATAM", "various"),    # BP Batam free-trade zone
    214: ("SE", "various"),
    15: ("PERMEN", "various"),
    14: ("PERLEMBAGA", "various"),
}

AGENCIES = {
    "dpr_presiden": {"zh": "国会与总统", "en": "Parliament & President", "id": "DPR & Presiden"},
    "presiden": {"zh": "总统", "en": "President", "id": "Presiden"},
    "kemenkeu": {"zh": "财政部", "en": "Ministry of Finance", "id": "Kementerian Keuangan"},
    "djp": {"zh": "税务总局", "en": "Directorate General of Taxes", "id": "Direktorat Jenderal Pajak"},
    "djbc": {"zh": "海关与消费税总局", "en": "Customs & Excise", "id": "Direktorat Jenderal Bea dan Cukai"},
    "kemendag": {"zh": "贸易部", "en": "Ministry of Trade", "id": "Kementerian Perdagangan"},
    "kemenperin": {"zh": "工业部", "en": "Ministry of Industry", "id": "Kementerian Perindustrian"},
    "bkpm": {"zh": "投资部/BKPM", "en": "Ministry of Investment/BKPM", "id": "Kementerian Investasi/BKPM"},
    "kemenkes": {"zh": "卫生部", "en": "Ministry of Health", "id": "Kementerian Kesehatan"},
    "bpom": {"zh": "食品药品监督管理局 BPOM", "en": "BPOM (Food & Drug Authority)", "id": "BPOM"},
    "kemnaker": {"zh": "劳工部", "en": "Ministry of Manpower", "id": "Kementerian Ketenagakerjaan"},
    "imigrasi": {"zh": "移民总局", "en": "Immigration", "id": "Direktorat Jenderal Imigrasi"},
    "kemenkumham": {"zh": "法律部", "en": "Ministry of Law", "id": "Kementerian Hukum"},
    "bpjs": {"zh": "社保 BPJS", "en": "BPJS (social security)", "id": "BPJS"},
    "komdigi": {"zh": "通信与数字部", "en": "Ministry of Communication & Digital", "id": "Kementerian Komunikasi dan Digital"},
    "bi": {"zh": "印尼央行", "en": "Bank Indonesia", "id": "Bank Indonesia"},
    "ojk": {"zh": "金融服务管理局 OJK", "en": "OJK (Financial Services Authority)", "id": "Otoritas Jasa Keuangan"},
    "bsn": {"zh": "国家标准局 BSN", "en": "BSN (National Standards)", "id": "Badan Standardisasi Nasional"},
    "bpjph": {"zh": "清真产品认证机构 BPJPH", "en": "BPJPH (Halal Agency)", "id": "BPJPH"},
    "kementan": {"zh": "农业部", "en": "Ministry of Agriculture", "id": "Kementerian Pertanian"},
    "kppu": {"zh": "商业竞争监督委员会 KPPU", "en": "KPPU (Competition Commission)", "id": "KPPU"},
    "esdm": {"zh": "能源与矿产资源部", "en": "Ministry of Energy & Mineral Resources", "id": "Kementerian ESDM"},
    "kkp": {"zh": "海洋与渔业部", "en": "Ministry of Marine Affairs & Fisheries", "id": "Kementerian Kelautan dan Perikanan"},
    "kemenhub": {"zh": "交通部", "en": "Ministry of Transportation", "id": "Kementerian Perhubungan"},
    "atrbpn": {"zh": "土地与空间规划部 ATR/BPN", "en": "Ministry of Agrarian Affairs & Spatial Planning (ATR/BPN)", "id": "Kementerian ATR/BPN"},
    "klh": {"zh": "环境部", "en": "Ministry of Environment", "id": "Kementerian Lingkungan Hidup"},
    "kemenhut": {"zh": "林业部", "en": "Ministry of Forestry", "id": "Kementerian Kehutanan"},
    "umkm": {"zh": "中小微企业部", "en": "Ministry of MSMEs", "id": "Kementerian UMKM"},
    "kemenko": {"zh": "经济统筹部", "en": "Coordinating Ministry for Economic Affairs", "id": "Kemenko Perekonomian"},
    "various": {"zh": "其他部门", "en": "Other agencies", "id": "Instansi lain"},
}

MINISTRY_SOURCES = [
    {"agency": "jdihn", "name": "JDIH Nasional", "url": "https://jdihn.go.id/", "adapter": "portal"},
    {"agency": "setneg", "name": "peraturan.go.id (Kemenkum)", "url": "https://peraturan.go.id/", "adapter": "portal"},
    {"agency": "kemenkeu", "name": "JDIH Kemenkeu", "url": "https://jdih.kemenkeu.go.id/", "adapter": "portal"},
    {"agency": "djp", "name": "Peraturan Pajak DJP", "url": "https://pajak.go.id/id/peraturan", "adapter": "portal"},
    {"agency": "djbc", "name": "Bea Cukai · JDIH Kemenkeu", "url": "https://jdih.kemenkeu.go.id/search?teu=Direktorat+Jenderal+Bea+dan+Cukai&order=desc", "adapter": "portal"},
    {"agency": "kemendag", "name": "JDIH Kemendag", "url": "https://jdih.kemendag.go.id/", "adapter": "portal"},
    {"agency": "kemenperin", "name": "JDIH Kemenperin", "url": "https://jdih.kemenperin.go.id/", "adapter": "portal"},
    {"agency": "bkpm", "name": "Investasi/BKPM · peraturan.go.id", "url": "https://peraturan.go.id/permen?pemrakarsa=216", "adapter": "portal"},
    {"agency": "kemenkes", "name": "JDIH Kemenkes", "url": "https://jdih.kemkes.go.id/", "adapter": "portal"},
    {"agency": "bpom", "name": "JDIH BPOM", "url": "https://jdih.pom.go.id/", "adapter": "portal"},
    {"agency": "kemnaker", "name": "JDIH Kemnaker", "url": "https://jdih.kemnaker.go.id/", "adapter": "portal"},
    {"agency": "imigrasi", "name": "Imigrasi · peraturan.go.id", "url": "https://peraturan.go.id/permen?pemrakarsa=179", "adapter": "portal"},
    {"agency": "bpjs", "name": "BPJS Ketenagakerjaan Regulasi", "url": "https://www.bpjsketenagakerjaan.go.id/", "adapter": "todo"},
    {"agency": "komdigi", "name": "JDIH Komdigi", "url": "https://jdih.komdigi.go.id/", "adapter": "portal"},
    {"agency": "bi", "name": "Peraturan BI", "url": "https://www.bi.go.id/id/publikasi/peraturan/", "adapter": "bpk"},
    {"agency": "ojk", "name": "Regulasi OJK", "url": "https://www.ojk.go.id/id/regulasi/", "adapter": "bpk"},
    {"agency": "bpjph", "name": "JDIH BPJPH", "url": "https://jdih.halal.go.id/", "adapter": "portal"},
    {"agency": "kementan", "name": "Kementan · peraturan.go.id", "url": "https://peraturan.go.id/permen?pemrakarsa=47", "adapter": "portal"},
    {"agency": "esdm", "name": "ESDM · peraturan.go.id", "url": "https://peraturan.go.id/permen?pemrakarsa=26", "adapter": "portal"},
    {"agency": "kkp", "name": "KKP · peraturan.go.id", "url": "https://peraturan.go.id/permen?pemrakarsa=29", "adapter": "portal"},
    {"agency": "kemenhub", "name": "Kemenhub · peraturan.go.id", "url": "https://peraturan.go.id/permen?pemrakarsa=69", "adapter": "portal"},
    {"agency": "atrbpn", "name": "ATR/BPN · peraturan.go.id", "url": "https://peraturan.go.id/permen?pemrakarsa=91", "adapter": "portal"},
    {"agency": "bsn", "name": "JDIH BSN", "url": "https://jdih.bsn.go.id/", "adapter": "bpk"},
    {"agency": "klh", "name": "KLH · peraturan.go.id", "url": "https://peraturan.go.id/permen?pemrakarsa=192", "adapter": "portal"},
    {"agency": "kemenhut", "name": "Kemenhut · peraturan.go.id", "url": "https://peraturan.go.id/permen?pemrakarsa=28", "adapter": "portal"},
    {"agency": "umkm", "name": "UMKM · peraturan.go.id", "url": "https://peraturan.go.id/permen?pemrakarsa=194", "adapter": "portal"},
]
