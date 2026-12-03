"""YUSUF NEWS - Default Sources Library (system catalog, separate from user sources).

Every feed URL here was fetched and parsed by the app's own feed tester on Dec 3, 2026
(see LIBRARY_CHECKED). Nothing is assumed: a publisher with no usable official RSS is
listed as rss_status="unavailable" with feed_url=None and can never be activated.

rss_status:
  verified     tested OK on LIBRARY_CHECKED and the publisher's own site/RSS page lists the feed
  tested       tested OK (valid feed, items with title/link/date) but the publisher's listing of
               this exact URL was not confirmed by our check; usable, shown with that caveat
  unavailable  no official RSS found, or the publisher blocks/ignores automated access
               (HTTP 403/404, malformed or empty feed); shown but never activatable

Rights defaults (see SOURCE-RIGHTS.md): every entry is link-only (headline, publisher,
date, link) except BBC, whose terms allow unchanged feed content with linked credit for
personal use. Images are off everywhere. The user can change switches per source.
"""
LIBRARY_CHECKED = "2026-12-03"

LINK_ONLY = ("Terms for displaying excerpts/images from this feed are not confirmed. "
             "Link-only by default (headline, publisher, date, link to the original). "
             "Enable excerpt only after checking the publisher's terms.")
LINK_ONLY_AR = "شروط عرض المقتطفات/الصور من هذا المصدر غير مؤكدة، فالوضع الافتراضي رابط فقط (العنوان والناشر والتاريخ ورابط الأصل)."
BBC_NOTE = ("BBC terms (bbc.com/terms, s.15): feed content must remain unchanged with prominent linked "
            "credit to BBC; personal, non-commercial use only. Business use requires BBC permission.")
NO_RSS = "No official working RSS/Atom feed could be confirmed. Shown for reference; cannot be activated."

def E(key, group, name, name_en, web, country, cat, lang, feed, status, desc, excerpt=0, note=None):
    return dict(key=key, group=group, name=name, name_en=name_en, website_url=web, country=country,
                category=cat, language=lang, feed_url=feed, rss_status=status, description=desc,
                show_excerpt=excerpt,
                usage_note=note or (NO_RSS if status == "unavailable" else LINK_ONLY))

GROUPS = [
    ("agencies", "وكالات الأنباء العالمية", "Global news agencies"),
    ("arabic", "المصادر العربية", "Arabic sources"),
    ("egypt", "المصادر المصرية", "Egyptian sources"),
    ("tech", "مصادر التكنولوجيا", "Technology"),
    ("business", "الاقتصاد والأعمال", "Economy & business"),
    ("sports", "الرياضة", "Sports"),
]

LIBRARY = [
 # agencies
 E("reuters","agencies","رويترز","Reuters","https://www.reuters.com","International","world","en",None,"unavailable","وكالة أنباء عالمية. أوقفت خلاصات RSS العامة."),
 E("ap","agencies","أسوشيتد برس (AP)","Associated Press (AP)","https://apnews.com","United States","world","en",None,"unavailable","وكالة أنباء أمريكية. لا خلاصة RSS رسمية متاحة."),
 E("afp","agencies","وكالة الصحافة الفرنسية (AFP)","Agence France-Presse (AFP)","https://www.afp.com","France","world","en",None,"unavailable","وكالة أنباء فرنسية. لا خلاصة RSS عامة."),
 E("anadolu","agencies","وكالة الأناضول","Anadolu Agency","https://www.aa.com.tr/en","Turkey","world","en","https://www.aa.com.tr/en/rss/default?cat=world","verified","أخبار العالم من الأناضول (الإنجليزية)."),
 E("xinhua","agencies","شينخوا","Xinhua","http://www.news.cn/english","International","world","en","http://www.news.cn/english/rss/worldrss.xml","verified","أخبار العالم من شينخوا (الإنجليزية)."),
 E("dw","agencies","دويتشه فيله (DW) عربية","Deutsche Welle (DW) Arabic","https://www.dw.com/ar","Germany","world","ar","https://rss.dw.com/rdf/rss-ar-all","tested","كل أخبار DW بالعربية."),
 # arabic
 E("cnn_ar","arabic","CNN بالعربية","CNN Arabic","https://arabic.cnn.com","United States","world","ar","https://arabic.cnn.com/rss","tested","الخلاصة العامة لـ CNN بالعربية."),
 E("bbc_ar","arabic","بي بي سي عربي","BBC News Arabic","https://www.bbc.com/arabic","United Kingdom","world","ar","https://feeds.bbci.co.uk/arabic/rss.xml","verified","الخلاصة الرسمية لـ BBC عربي.",1,BBC_NOTE),
 E("aljazeera","arabic","الجزيرة","Al Jazeera","https://www.aljazeera.net","Qatar","world","ar","https://www.aljazeera.net/rss","tested","الخلاصة العامة للجزيرة نت."),
 E("sky_ar","arabic","سكاي نيوز عربية","Sky News Arabia","https://www.skynewsarabia.com","UAE","breaking","ar","https://www.skynewsarabia.com/web/rss","verified","الخلاصة العامة لسكاي نيوز عربية."),
 E("aawsat","arabic","الشرق الأوسط","Asharq Al-Awsat","https://aawsat.com","Saudi Arabia","world","ar","https://aawsat.com/feed","tested","الخلاصة العامة لجريدة الشرق الأوسط."),
 E("alarabiya","arabic","العربية","Al Arabiya","https://www.alarabiya.net","Saudi Arabia","world","ar",None,"unavailable","الموقع يمنع الوصول الآلي إلى الخلاصة (HTTP 403)."),
 E("spa","arabic","وكالة الأنباء السعودية (SPA)","Saudi Press Agency (SPA)","https://www.spa.gov.sa","Saudi Arabia","local","ar",None,"unavailable","لم نجد خلاصة RSS صالحة (الاستجابة غير مطابقة للتنسيق)."),
 E("mena","arabic","وكالة أنباء الشرق الأوسط (MENA)","Middle East News Agency (MENA)","https://www.mena.org.eg","Egypt","local","ar",None,"unavailable","الموقع يمنع الوصول الآلي إلى الخلاصة (HTTP 403)."),
 # egypt
 E("sis","egypt","الهيئة العامة للاستعلامات","State Information Service (SIS)","https://www.sis.gov.eg","Egypt","local","ar",None,"unavailable","تعذر الوصول إلى الخلاصة (خطأ شهادة SSL)."),
 E("ahram","egypt","بوابة الأهرام","Ahram Gate","https://gate.ahram.org.eg","Egypt","local","ar",None,"unavailable","الموقع يمنع الوصول الآلي إلى الخلاصة (HTTP 403)."),
 E("youm7","egypt","اليوم السابع","Youm7","https://www.youm7.com","Egypt","local","ar","https://www.youm7.com/rss/SectionRss?SectionID=65","verified","خلاصة قسم واحد معلنة من الموقع (SectionID=65)."),
 E("almasry","egypt","المصري اليوم","Al-Masry Al-Youm","https://www.almasryalyoum.com","Egypt","local","ar",None,"unavailable","الرابط يستجيب لكنه لا يعيد أي أخبار."),
 E("shorouk","egypt","الشروق","Shorouk News","https://www.shorouknews.com","Egypt","local","ar",None,"unavailable","لم نجد خلاصة RSS صالحة (تنسيق غير صحيح)."),
 E("masrawy","egypt","مصراوي","Masrawy","https://www.masrawy.com","Egypt","local","ar",None,"unavailable","لم نجد خلاصة RSS صالحة."),
 # tech
 E("techcrunch","tech","TechCrunch","TechCrunch","https://techcrunch.com","United States","technology","en","https://techcrunch.com/feed/","tested","أخبار التقنية والشركات الناشئة."),
 E("verge","tech","The Verge","The Verge","https://www.theverge.com","United States","technology","en","https://www.theverge.com/rss/index.xml","verified","أخبار التقنية."),
 E("ars","tech","Ars Technica","Ars Technica","https://arstechnica.com","United States","technology","en","https://feeds.arstechnica.com/arstechnica/index","tested","أخبار التقنية والعلوم."),
 E("wired","tech","Wired","Wired","https://www.wired.com","United States","technology","en","https://www.wired.com/feed/rss","verified","أخبار التقنية والثقافة الرقمية."),
 E("mit","tech","MIT Technology Review","MIT Technology Review","https://www.technologyreview.com","United States","technology","en","https://www.technologyreview.com/feed/","verified","تقنية وذكاء اصطناعي."),
 E("zdnet","tech","ZDNET","ZDNET","https://www.zdnet.com","United States","technology","en","https://www.zdnet.com/news/rss.xml","tested","أخبار التقنية للأعمال."),
 # business
 E("cnbc_ar","business","CNBC عربية","CNBC Arabia","https://www.cnbcarabia.com","UAE","economy","ar",None,"unavailable","لم نجد خلاصة RSS صالحة (تنسيق غير صحيح)."),
 E("bloomberg","business","Bloomberg","Bloomberg","https://www.bloomberg.com","United States","economy","en","https://feeds.bloomberg.com/markets/news.rss","tested","أخبار الأسواق."),
 E("ft","business","Financial Times","Financial Times","https://www.ft.com","United Kingdom","economy","en","https://www.ft.com/rss/home","verified","العناوين الرئيسية. المحتوى الكامل خلف اشتراك."),
 E("forbes","business","Forbes","Forbes","https://www.forbes.com","United States","economy","en","https://www.forbes.com/business/feed/","tested","قسم الأعمال."),
 E("eme","business","Economy Middle East","Economy Middle East","https://economymiddleeast.com","UAE","economy","en","https://economymiddleeast.com/feed/","verified","اقتصاد الشرق الأوسط."),
 # sports
 E("fifa","sports","FIFA","FIFA","https://www.fifa.com","International","sports","en",None,"unavailable","لم نجد خلاصة RSS صالحة (الاستجابة غير مطابقة للتنسيق)."),
 E("espn","sports","ESPN","ESPN","https://www.espn.com","United States","sports","en","https://www.espn.com/espn/rss/news","verified","أخبار ESPN الرياضية."),
 E("bbc_sport","sports","BBC Sport","BBC Sport","https://www.bbc.com/sport","United Kingdom","sports","en","https://feeds.bbci.co.uk/sport/rss.xml","verified","أخبار بي بي سي الرياضية.",1,BBC_NOTE),
 E("goal","sports","Goal","Goal","https://www.goal.com","International","sports","en",None,"unavailable","لم نجد خلاصة RSS رسمية (الرابط المعروف يرجع 404)."),
]
LIB_BY_KEY = {e["key"]: e for e in LIBRARY}
