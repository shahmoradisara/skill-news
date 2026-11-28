import json, hashlib, re, sys, os, urllib.request, urllib.parse
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
import xml.etree.ElementTree as ET

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'docs', 'news.json')
KEEP_DAYS = 21
MAX_ITEMS = 260
UA = 'Mozilla/5.0 (compatible; SkillNewsBot/1.0)'
FA_KW = ['مهارت', 'فنی و حرفه', 'فنی‌وحرفه', 'فنی‌و‌حرفه', 'کارآموز', 'المپیاد مهارت']
EN_KW = ['vocational', 'tvet', 'skills', 'apprentice', 'worldskills', 'training']

SOURCES = [
    {'id': 'tvto', 'name': 'رسانه‌ها دربارهٔ سازمان آموزش فنی و حرفه‌ای', 'group': 'iran', 'via': 'bing', 'q': 'سازمان آموزش فنی و حرفه‌ای کشور', 'lang': 'fa'},
    {'id': 'mcls', 'name': 'رسانه‌ها دربارهٔ وزارت کار و مهارت', 'group': 'iran', 'via': 'bing', 'q': 'وزارت کار مهارت', 'lang': 'fa'},
    {'id': 'ut', 'name': 'رسانه‌ها دربارهٔ دانشگاه تهران و مهارت', 'group': 'iran', 'via': 'bing', 'q': 'دانشگاه تهران مهارت', 'lang': 'fa'},
    {'id': 'skill', 'name': 'جست‌وجوی خبری «مهارت‌آموزی»', 'group': 'iran', 'via': 'bing', 'q': 'مهارت‌آموزی', 'lang': 'fa'},
    {'id': 'olympiad', 'name': 'جست‌وجوی خبری «المپیاد ملی مهارت»', 'group': 'iran', 'via': 'bing', 'q': 'المپیاد ملی مهارت', 'lang': 'fa'},
    {'id': 'institutes', 'name': 'جست‌وجوی خبری «آموزشگاه فنی و حرفه‌ای»', 'group': 'iran', 'via': 'bing', 'q': 'آموزشگاه فنی و حرفه‌ای', 'lang': 'fa'},
    {'id': 'irna', 'name': 'ایرنا', 'group': 'iran', 'via': 'rss', 'url': 'https://www.irna.ir/rss', 'lang': 'fa'},
    {'id': 'isna', 'name': 'ایسنا', 'group': 'iran', 'via': 'rss', 'url': 'https://www.isna.ir/rss', 'lang': 'fa'},
    {'id': 'mehr', 'name': 'خبرگزاری مهر', 'group': 'iran', 'via': 'rss', 'url': 'https://www.mehrnews.com/rss', 'lang': 'fa'},
    {'id': 'yjc', 'name': 'باشگاه خبرنگاران جوان', 'group': 'iran', 'via': 'rss', 'url': 'https://www.yjc.ir/fa/rss/allnews', 'lang': 'fa'},
    {'id': 'ilna', 'name': 'ایلنا (خبرگزاری کار ایران)', 'group': 'iran', 'via': 'rss', 'url': ['https://www.ilna.ir/rss', 'https://www.ilna.ir/feeds/', 'https://www.ilna.ir/rss/allnews', 'https://www.ilna.ir/feed'], 'lang': 'fa'},
    {'id': 'ilo', 'name': 'سازمان بین‌المللی کار (ILO)', 'group': 'intl', 'via': 'google-site', 'q': 'site:ilo.org skills vocational training', 'lang': 'en'},
    {'id': 'unesco', 'name': 'یونسکو — آموزش فنی و حرفه‌ای', 'group': 'intl', 'via': 'google', 'q': 'UNESCO TVET technical vocational education', 'lang': 'en'},
    {'id': 'worldskills', 'name': 'WorldSkills', 'group': 'intl', 'via': 'google', 'q': 'WorldSkills', 'lang': 'en'},
    {'id': 'cedefop', 'name': 'Cedefop (مرکز اروپایی توسعهٔ آموزش حرفه‌ای)', 'group': 'intl', 'via': 'google-site', 'q': 'site:cedefop.europa.eu vocational', 'lang': 'en'},
]


def now():
    return datetime.now(timezone.utc).replace(microsecond=0)


def iso(d):
    return d.astimezone(timezone.utc).replace(microsecond=0).isoformat()


def get(url):
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'application/rss+xml, application/xml, text/xml, */*'})
    with urllib.request.urlopen(req, timeout=25) as r:
        return r.read()


def when(txt):
    if not txt:
        return None
    try:
        d = parsedate_to_datetime(txt.strip())
        if d.tzinfo is None:
            d = d.replace(tzinfo=timezone.utc)
        return d
    except Exception:
        try:
            return datetime.fromisoformat(txt.strip().replace('Z', '+00:00'))
        except Exception:
            return None


def local(tag):
    return tag.split('}')[-1]


def child(el, name):
    for c in el:
        if local(c.tag) == name:
            return (c.text or '').strip()
    return ''


def clean(t):
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', t or '')).strip()


def hits(text, kws):
    low = text.lower()
    return [k for k in kws if k.lower() in low]


def parse(xml_bytes, src):
    root = ET.fromstring(xml_bytes)
    out = []
    for it in root.iter():
        if local(it.tag) not in ('item', 'entry'):
            continue
        title = clean(child(it, 'title'))
        link = child(it, 'link')
        if not link:
            for c in it:
                if local(c.tag) == 'link' and c.get('href'):
                    link = c.get('href')
        pub = when(child(it, 'pubDate') or child(it, 'published') or child(it, 'updated'))
        outlet = ''
        for c in it:
            if local(c.tag) in ('Source', 'source') and (c.text or '').strip():
                outlet = c.text.strip()
        if src['via'] == 'bing' and 'apiclick' in link:
            q = urllib.parse.parse_qs(urllib.parse.urlparse(link).query)
            link = (q.get('url') or [link])[0]
        if src['via'].startswith('google') and outlet and title.endswith(' - ' + outlet):
            title = title[: -len(outlet) - 3].strip()
        if not title or not link:
            continue
        out.append({'title': title, 'link': link, 'published': iso(pub) if pub else None, 'outlet': outlet, 'summary': clean(child(it, 'description'))})
    return out


def url_for(src):
    if src['via'] == 'bing':
        return ['https://www.bing.com/news/search?' + urllib.parse.urlencode({'q': src['q'], 'format': 'rss', 'setlang': 'fa', 'cc': 'IR'}),
                'https://news.google.com/rss/search?' + urllib.parse.urlencode({'q': src['q'], 'hl': 'fa', 'gl': 'IR', 'ceid': 'IR:fa'})]
    if src['via'].startswith('google'):
        fa = src['lang'] == 'fa'
        return 'https://news.google.com/rss/search?' + urllib.parse.urlencode({'q': src['q'], 'hl': 'fa' if fa else 'en', 'gl': 'IR' if fa else 'US', 'ceid': 'IR:fa' if fa else 'US:en'})
    return src['url']


def main():
    prev = {'items': [], 'sources': []}
    try:
        prev = json.load(open(OUT, encoding='utf8'))
    except Exception:
        pass
    old_items = {i['id']: i for i in prev.get('items', [])}
    old_src = {s['id']: s for s in prev.get('sources', [])}
    t = now()
    stamp = iso(t)
    items = dict(old_items)
    sources = []
    for src in SOURCES:
        st = {'id': src['id'], 'name': src['name'], 'group': src['group'], 'via': src['via'], 'checked': stamp, 'status': 'ok', 'items': 0, 'matched': 0,
              'last_ok': old_src.get(src['id'], {}).get('last_ok')}
        try:
            u = url_for(src)
            got, last = None, None
            for one in (u if isinstance(u, list) else [u]):
                try:
                    got = parse(get(one), src)
                    break
                except Exception as e:
                    last = e
            if got is None:
                raise last
            kws = FA_KW if src['lang'] == 'fa' else EN_KW
            st['items'] = len(got)
            for g in got:
                if src['via'] == 'rss' or src['via'] == 'google-site':
                    m = hits(g['title'] + ' ' + g['summary'], kws)
                    if not m:
                        continue
                else:
                    m = hits(g['title'] + ' ' + g['summary'], kws) or [src['q']]
                iid = hashlib.sha1(g['link'].encode('utf8')).hexdigest()[:16]
                first = items.get(iid, {}).get('fetched_first', stamp)
                items[iid] = {'id': iid, 'title': g['title'], 'link': g['link'], 'source': src['id'], 'source_name': src['name'], 'outlet': g['outlet'],
                              'group': src['group'], 'lang': src['lang'], 'via': src['via'], 'published': g['published'], 'fetched': stamp, 'matched': m, 'fetched_first': first}
                st['matched'] += 1
            st['last_ok'] = stamp
        except Exception as e:
            st['status'] = 'error'
            st['error'] = str(e)[:120]
        sources.append(st)
        print(src['id'], st['status'], st['items'], st['matched'], st.get('error', ''))
    cut = t - timedelta(days=KEEP_DAYS)
    keep = []
    for i in items.values():
        d = when(i.get('published') or i.get('fetched_first'))
        if d is None or d >= cut:
            keep.append(i)
    keep.sort(key=lambda x: x.get('published') or '', reverse=True)
    keep = keep[:MAX_ITEMS]
    if not any(s['status'] == 'ok' and s['matched'] for s in sources) and prev.get('items'):
        print('no source produced items; keeping previous file')
        sys.exit(0)
    data = {'generated': stamp, 'poll_minutes': 360, 'stale_hours': 72, 'sources': sources, 'items': keep}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(data, open(OUT, 'w', encoding='utf8'), ensure_ascii=False, separators=(',', ':'))
    print('wrote', len(keep), 'items')


if __name__ == '__main__':
    main()
