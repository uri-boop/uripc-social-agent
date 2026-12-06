"""Builds varied captions so the feed doesn't repeat the same text every post.
The choice is deterministic (post id + cycle), so the same ad gets a different
text in the next cycle. Edit the lists below freely."""

PHONE = "054-7800270"
SIGN = "אורי פליטי | URI PC – מחבר אנשים למחשבים"

BODIES = [
    "טכנאי מחשבים עד הבית, בטבעון, בחיפה ובעמק יזרעאל.\nשירות מקצועי, אמין ובמחירים נוחים.",
    "מגיע אליכם הביתה או לעסק, מאבחן, מסביר מה קרה ופותר.\nבלי מילים מסובכות ובלי הפתעות במחיר.",
    "רוב התקלות נפתרות בביקור אחד.\nשירות אישי בטבעון, חיפה והעמק, לבתים ולעסקים קטנים.",
    "לא צריך לסחוב את המחשב למעבדה.\nאני מגיע, בודק ומסדר אצלכם, ומסביר מה כדאי לעשות כדי שזה לא יחזור.",
    "שנים של ניסיון בתמיכה במחשבים, ברשתות וב-Microsoft 365.\nעכשיו גם קרוב אליכם: טבעון, חיפה ועמק יזרעאל.",
    "טכנאי מקומי שעונה לטלפון.\nתיקונים, שדרוגים, גיבויים, רשתות ומדפסות, בבית ובעסק.",
    "יש דברים שעדיף לא לנסות לבד.\nבדיקה מקצועית חוסכת זמן, כסף וקבצים שהלכו לאיבוד.",
    "מחשבים, נייד, WiFi, מדפסות וחשבונות מייל.\nמסדרים הכול במקום אחד, עם סבלנות ובגובה העיניים.",
]

CTAS = [
    f"📞 {PHONE}",
    f"📲 שלחו וואטסאפ ל-{PHONE} ונקבע זמן",
    f"📞 להתייעצות או לתיאום ביקור: {PHONE}",
    f"💬 כתבו לי בהודעה פרטית או בוואטסאפ: {PHONE}",
    f"📞 {PHONE} | מענה גם בוואטסאפ",
]

CORE = ["#URIPC", "#טכנאימחשבים"]
AREA = ["#טבעון", "#קרייתטבעון", "#חיפה", "#עמקיזרעאל", "#טכנאיעדהבית", "#יוקנעם", "#נשר", "#עמקיזרעאלעסקים"]
TOPICS = {  # keyword in headline -> extra hashtags
    "מדפס": ["#מדפסת", "#תיקוןמדפסות"],
    "wifi": ["#ראוטר", "#אינטרנטביתי"],
    "ראוטר": ["#ראוטר", "#אינטרנטביתי"],
    "רשת": ["#תקשורתמחשבים", "#רשתות"],
    "גיבוי": ["#גיבוי", "#שחזורקבצים"],
    "שחזור": ["#שחזורקבצים", "#גיבוי"],
    "עסק": ["#עסקיםקטנים", "#תמיכתIT"],
    "משרד": ["#עסקיםקטנים", "#תמיכתIT"],
    "365": ["#Microsoft365", "#תמיכתIT"],
    "outlook": ["#Outlook", "#Microsoft365"],
    "ssd": ["#SSD", "#שדרוגמחשב"],
    "שדרוג": ["#שדרוגמחשב"],
    "ram": ["#שדרוגמחשב"],
    "וירוס": ["#אבטחתמידע", "#וירוסים"],
    "חשוד": ["#אבטחתמידע", "#פישינג"],
    "סיסמ": ["#אבטחתמידע"],
    "קוד אימות": ["#אבטחתמידע"],
    "גיימ": ["#גיימינג", "#מחשבגיימינג"],
    "windows": ["#Windows11", "#Windows"],
    "איטי": ["#מחשבאיטי"],
    "מבוגרים": ["#עזרהלמבוגרים"],
    "טיפ": ["#טיפיםלמחשב"],
}


def hashtags(headline, seed, extra=()):
    h = headline.lower(); tags = list(CORE) + list(extra)
    for k, v in TOPICS.items():
        if k in h:
            tags += [t for t in v if t not in tags]
    for i in range(3):
        t = AREA[(seed + i * 3) % len(AREA)]
        if t not in tags: tags.append(t)
    return " ".join(tags[:10])


def ad_caption(post, cycle):
    """Returns (text_without_hashtags, hashtags). Posts with "fixed_caption": true keep their text."""
    cap = post["caption"]
    if post.get("fixed_caption"):
        body = "\n".join(l for l in cap.split("\n") if not l.strip().startswith("#")).strip()
        tags = " ".join(w for w in cap.split() if w.startswith("#"))
        return body, tags
    headline = cap.split("\n")[0].strip()
    seed = int(post["id"]) * 7 + cycle * 3
    body = BODIES[seed % len(BODIES)]
    cta = CTAS[(seed // 2 + cycle) % len(CTAS)]
    return f"{headline}\n\n{body}\n\n{cta}\n{SIGN}", hashtags(headline, seed)


def tip_caption(tip, seed=0):
    lines = [f"{tip['title']} 👇", "", tip["intro"], ""]
    lines += [f"{i}. {s['t']}" for i, s in enumerate(tip["slides"], start=1)]
    lines += ["", "📌 שמרו את הפוסט לפעם הבאה ושתפו עם מי שצריך.",
              f"צריכים עזרה עם זה? 📞 {PHONE} (גם בוואטסאפ)", SIGN]
    return "\n".join(lines), hashtags(tip["title"], seed, extra=["#טיפיםלמחשב"])
