"""Filename / folder-name cleaner for the messy 电影 & 剧集 folders."""
import re

CURRENT_YEAR = 2026

# domain-ish junk + Chinese site promo words
_DOMAIN_RE = re.compile(
    r"(?:www\.)?[A-Za-z0-9][A-Za-z0-9\-]{1,30}\.(?:com|net|org|me|cn|co|cc|tv|la|info|xyz|top|vip|io|to|site|club|win|mobi|pw|cc)\b",
    re.I,
)
_SITE_WORDS = (
    "电影天堂|阳光电影|电影港|电影巴士|高清影视之家|最新电影|66影视|6v电影|人人影视|飘花电影|"
    "电影街|bt天堂|迅雷电影天堂|天天美剧|电影首发站|bt之家|影视之家|电影乐园|小调网|电影下载|"
    "最新影视|VIP影视|RARBG|Rarbg|YTS|YIFY|RARBG\\.COM|电影天堂论坛|蓝光影院|MP4BA|片源网|无极电影|"
    "高清MP4|电影蜜蜂|哔嘀影视|片库网|达达兔|新视觉影院|木瓜影院|小小影视|八哥网|大师兄影视|酷吧电影|"
)
_SITE_WORDS_RE = re.compile("(?:" + _SITE_WORDS.rstrip("|") + ")", re.I)
_PROMO_RE = re.compile(
    r"(?:地址发布页|收藏不迷路|发布页|收藏本站|永久地址|最新网址|官方网址|官网|手机版|扫码|https?://\S+|"
    r"高清在线观看|免费在线观看|下载地址|迅雷下载|磁力下载|高清下载|无水印|高码版?|收藏|不迷路|"
    r"资源网|电影网|影视网|首发|论坛|网址)",
    re.I,
)

_BRACKETS = re.compile(r"[\[【(（{<]([^\]】)）}>]*)[\]】)）}>]")

_YEAR_RE = re.compile(r"(?<![0-9])(19[5-9][0-9]|20[0-2][0-9])(?![0-9])")

# quality / source / codec / audio tokens we strip from titles
_QUALITY_WORDS = (
    r"2160p|1080p|1080i|720p|576p|480p|4k|8k|uhd|fhd|fullhd|hd|hdr10\+?|hdr10plus|hdr|dv|dovi|sdr|dolby\.?vision|"
    r"remux|bluray|blu-ray|bdrip|brrip|bdremux|bd|web-dl|webdl|webrip|web|hdtv|hdrip|dvdrip|dvdscr|dvd|hd-dvd|"
    r"x265|x264|h\.?\s?265|h\.?\s?264|hevc|avc|av1|xvid|divx|10bit|8bit|12bit|hi10p|264|265|"
    r"aac(?:\d(?:\.\d)?)?|ac3|eac3|ddp?(?:5\.1|2\.0|7\.1)?|dts(?:-hd)?(?:\.?ma)?|truehd|atmos|flac|mp3|opus|"
    r"5\.1|7\.1|2\.0|2audio|3audio|8audio|multi|internal|proper|repack|readnfo|limited|rerip|"
    r"extended|unrated|uncut|imax|directors?\.?cut|dc|theatrical|hybrid|cut|"
    r"korsub|korean|kor|chs|cht|chz|gb|big5|eng|engsub|engsubbed|ensubbed|subbed|dubbed|hardsub|dual\.?audio|"
    r"chinese|mandarin|cantonese|english|japanese|spanish|french|german|italian|russian|portuguese|hindi|tamil|telugu|"
    r"thai|vietnamese|swedish|danish|dutch|norwegian|polish|turkish|arabic|hebrew|v\d(?![0-9])|"
    r"nf|netflix|amzn|dsnp|hmax|hbo|max|atvp|hulu|pcok|stan|itunes|baha|cr|fhd|paramount|peacock|mubi|ma|"
    r"hc|ts|tc|cam|hq|hqcam|camrip|hdts|hdts|60fps|120fps|hfr|"
    r"x26[45]-[A-Za-z0-9@]+"
)
_QUALITY_RE = re.compile(r"(?<![A-Za-z0-9])(" + _QUALITY_WORDS + r")(?![A-Za-z0-9])", re.I)

_ZH_FLAGS_RE = re.compile(
    r"(国英多音轨|国英双语|国粤英3语|国粤双语|国语配音|国粤双语双字|国英双语双字|国粤英三语双字|"
    r"中英双字|中英字幕|中英字幕|双语字幕|中文字幕|中文字幕|国语中字|国粤中字|粤语中字|中字|双字|"
    r"国语|粤语|英语|多音轨|配音|中英|国粤|国英|原盘|蓝光|高清|超清|抢先版|枪版|清晰版|修复|"
    r"导演剪辑版|未删减|删减版|加长版|完整版|预告片|花絮|修正版|修正|风格|特效|高码版?|高压版?|重制版|重制|"
    r"典藏版|纪念版|收藏版|外挂|内封|内嵌|硬字幕|软字幕|双版本|修复版|"
    r"第[一二三四五六七八九十0-9]+季|第[一二三四五六七八九十0-9]+集|更新至?[0-9]+集|全集|完结|连载中?)",
    re.I,
)

_JUNK_PUNCT = re.compile(r"[\s._\-–—·•~`!@#$%^&*+=|\\/:;\"'?，。！？；：、（）【】「」《》<>\[\]{}]+")
_CJK = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")


def norm_len(s: str) -> str:
    return _JUNK_PUNCT.sub("", s or "")


def _strip_brackets(s: str) -> str:
    """Remove bracket groups that look like site/quality junk; peel a year out and re-inject it."""
    kept_years = []

    def repl(m):
        inner = m.group(1).strip()
        if not inner:
            return " "
        if _DOMAIN_RE.search(inner) or _SITE_WORDS_RE.search(inner) or _PROMO_RE.search(inner):
            return " "
        # bracket content that is only quality/lang flags -> drop
        q = _QUALITY_RE.sub(" ", inner)
        q = _ZH_FLAGS_RE.sub(" ", q)
        q = re.sub(r"[\s._\-]+", " ", q).strip()
        yrs = _YEAR_RE.findall(inner)
        if yrs and len(q) < 8:
            kept_years.extend(yrs)
            return " "
        if not q or re.fullmatch(r"(?i)第?\s*\d+\s*(集|话|期)?", q):
            return " "
        return " " + inner + " "

    out = _BRACKETS.sub(repl, s)
    if kept_years:
        out += " " + kept_years[0]
    return out


def clean_title(raw: str) -> str:
    """Clean a candidate title string (no extension): drop junk, quality tokens, trailing group."""
    s = raw
    s = _DOMAIN_RE.sub(" ", s)
    s = _SITE_WORDS_RE.sub(" ", s)
    s = _PROMO_RE.sub(" ", s)
    s = _strip_brackets(s)
    s = s.replace("_", " ")
    s = re.sub(r"(?i)\bddp?\s?\d\s+\d\b", " ", s)                        # "DDP5 1" leftover
    s = re.sub(r"(?i)\s*(?:电影|剧集|影片)\s*$", "", s)                    # trailing "电影" label like "F1 电影"
    s = _ZH_FLAGS_RE.sub(" ", s)
    s = re.sub(r"(?i)\b(HD|BD|WEB|FHD|UHD)(?=\d{3,4})", r"\1 ", s)   # HD1080P / BD720P
    s = re.sub(r"(?i)\bv\s*\.?\s*\d\b", " ", s)                        # V 2 / V.2
    # trailing shouty quality-ish token like "BOBO" / "HD1080P" leftovers
    s = re.sub(r"(?<=\s)(?!(?:19|20)\d{2}\s*$)[A-Z0-9]{2,7}\s*$", " ", s)
    # cut a trailing release group after '-' only when the tail looks like a scene group tag (no CJK)
    m = re.search(r"\s-\s?([A-Za-z0-9@#\[\]\.]{2,25})\s*$", s)
    if m and not _CJK.search(m.group(1)):
        s = s[: m.start()]
    s = _QUALITY_RE.sub(" ", s)
    # trailing scene-group tag: anything after " -" that is pure ASCII ("-CM", " -ETHEL", " -groovyturquoise")
    m = re.search(r"\s+[-–][^A-Za-z0-9\u4e00-\u9fff]*[A-Za-z0-9@#\.][A-Za-z0-9@#\.\s\-]*$", s)
    if m and not _CJK.search(m.group(0)):
        s = s[: m.start()]
    # dots between latin words -> spaces, then leftover dot runs -> space
    s = re.sub(r"(?<=[A-Za-z0-9])\.(?=[A-Za-z0-9])", " ", s)
    s = re.sub(r"(?:\s*\.\s*)+", " ", s)
    s = re.sub(r"(?i)\b\d{3,4}\s*[x×]\s*\d{3,4}\b", " ", s)      # 1024X576
    s = re.sub(r"(?i)\b(1280|1920|2160|1080|720|480)\b", " ", s)
    s = re.sub(r"\s+", " ", s).strip(" -–—._:：,，·")
    s = re.sub(r"^[0-9]{1,2}\s*[\.\-、]\s*", "", s)  # leading episode index like "13." / "1 "
    return s.strip()


def split_year(raw: str, prefer_first=False):
    """Return (text_without_year, year|None): year from pre-clean string; uses the last plausible one."""
    years = []
    for m in _YEAR_RE.finditer(raw):
        y = int(m.group(1))
        if 1900 <= y <= CURRENT_YEAR + 1:
            years.append((m.start(), m.end(), y))
    if not years:
        return raw, None
    if prefer_first:
        st, en, y = years[0]
    else:
        st, en, y = years[-1]
    return raw[:st] + " " + raw[en:], y


def parse_movie_name(filename_stem: str, parent: str = "", grandparent: str = "", folder_is_show=False):
    """Return {'title', 'alt_title', 'year', 'candidates': [search queries]} for a movie file."""
    stem = re.sub(r"\.[A-Za-z0-9]{2,4}$", "", filename_stem)  # double ext like .mp4.rmvb leftovers
    p_cleaned = clean_title(parent) if parent else ""
    p_title, p_year = split_year(p_cleaned)

    f_cleaned = clean_title(stem)
    f_title, f_year = split_year(f_cleaned)

    # if the file name is junk (episode number / empty), fall back to the folder name
    def sensible(t: str) -> bool:
        t2 = _JUNK_PUNCT.sub("", t)
        if len(t2) < 2 or re.fullmatch(r"(?i)(season|s)\s*\d+|\d+", t2):
            return False
        # generic bucket folder names are not titles
        if re.fullmatch(r"(?i)(movie|movies|film|films|new|hd|tv|season|s)\d*", t2):
            return False
        if re.fullmatch(r"[\u4e00-\u9fff]{0,2}(电影|剧集|新片|合集|下载|未分类|分类|待整理|合集|系列)\d*年?", t2):
            return False
        return True

    title, year, source = (f_title, f_year, "file")
    if not sensible(f_title) or len(_JUNK_PUNCT.sub("", f_title)) <= 2:
        if sensible(p_title):
            title, year, source = p_title, (f_year or p_year), "folder"
    if year is None and p_year:
        year = p_year
    if not year and grandparent:
        gp = clean_title(grandparent)
        gp_t, gp_y = split_year(gp)
        if gp_y:
            year = gp_y

    title = title.strip(" -–—._:：,，")
    # drop subtitle after Chinese/English colon if the leading part is substantive
    cands = []
    if title:
        cands.append(title)
        for sep in ("：", ":"):
            if sep in title:
                left = title.split(sep, 1)[0].strip()
                if len(_JUNK_PUNCT.sub("", left)) >= 2:
                    cands.append(left)
    title_alt = p_title if (p_title and p_title != title and sensible(p_title)) else ""
    if title_alt and title_alt not in cands:
        cands.append(title_alt)
    # mixed CJK/Latin titles: add script-separated chunks as extra search queries
    if title and _CJK.search(title) and re.search(r"[A-Za-z]{2,}", title):
        runs = re.findall(
            r"[A-Za-z][A-Za-z0-9'&!.\-]*(?:\s+[A-Za-z0-9'&!.\-]+)*|[\u4e00-\u9fff][\u4e00-\u9fff0-9：:·、，,\s\-]*",
            title,
        )
        for seg in runs:
            seg = seg.strip(" ：:·、，,-")
            if len(norm_len(seg)) >= 3 and seg not in cands:
                cands.append(seg)
            for w in re.split(r"[\s：:·、，,]+", seg):
                w = w.strip(" -·")
                if len(norm_len(w)) >= 2 and w not in cands:
                    cands.append(w)
    # dedupe keeping order
    seen = set()
    cands = [c for c in cands if c and not (c in seen or seen.add(c))]
    return {"title": title or p_title, "alt_title": title_alt, "year": year, "source": source, "candidates": cands}
