"""Deterministic gold reports from an authorized, normalized CME data feed."""
import datetime as dt
import json
import os
import sys
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

RIYADH = ZoneInfo("Asia/Riyadh")
TARGET = "@forsah_ksa"

def require(ok, reason):
    if not ok:
        raise ValueError(reason)

def number(x, *, count=False, signed=False):
    require(type(x) in ((int,) if count else (int, float)), "Invalid number")
    require(abs(x) < 10**12 and (signed or x >= 0), "Out-of-range number")
    return x

def load_feed():
    url = os.environ["CME_AUTHORIZED_FEED_URL"]
    require(urlparse(url).scheme == "https", "Feed must use HTTPS")
    headers = {"Accept": "application/json"}
    token = os.getenv("CME_FEED_TOKEN")
    if token:
        headers["Authorization"] = "Bearer " + token
    with urlopen(Request(url, headers=headers), timeout=45) as response:
        require(urlparse(response.geturl()).scheme == "https", "HTTPS required")
        raw = response.read(5_000_001)
    require(len(raw) <= 5_000_000, "Feed too large")
    return json.loads(raw)

def validate(data, today):
    require(data["exchange"] == "CME" and data["product"] == "GC", "Wrong product")
    asof = dt.date.fromisoformat(data["as_of"])
    require(0 <= (today-asof).days <= 4, "Stale or future trading date")
    updated = dt.datetime.fromisoformat(data["updated_at"].replace("Z","+00:00"))
    require(updated.tzinfo is not None and updated <= dt.datetime.now(dt.timezone.utc)+dt.timedelta(minutes=5), "Invalid update timestamp")
    require(data["status"] in ("preliminary","final"), "Unknown report status")
    source = urlparse(data["source_url"])
    require(source.scheme == "https" and source.hostname and not source.username and not source.password and not source.query and not source.fragment, "Use a public citation URL without credentials")
    fut = data["future"]
    require(isinstance(fut["symbol"], str) and fut["symbol"].startswith("GC") and len(fut["symbol"]) <= 12 and fut["symbol"].isalnum(), "Invalid future")
    number(fut["settlement"])
    require(fut["settlement"] > 0, "Invalid settlement")
    require(dt.date.fromisoformat(fut["settlement_date"]) == asof, "Settlement date mismatch")
    seen = set()
    for s in data["series"]:
        require(s["kind"] in ("daily","weekly","monthly"), "Invalid series kind")
        require(isinstance(s["symbol"],str) and s["symbol"].isalnum() and len(s["symbol"])<=20, "Invalid series symbol")
        require(s["underlying"] == fut["symbol"], "Mismatched underlying")
        expiry = dt.date.fromisoformat(s["expiry"])
        require(expiry >= today, "Expired series")
        require(s["symbol"] not in seen, "Duplicate series")
        seen.add(s["symbol"])
        require(s["strikes"], "Missing strikes")
        keys = set()
        for row in s["strikes"]:
            require(row["type"] in ("CALL","PUT"), "Invalid option side")
            require(number(row["strike"]) > 0, "Invalid strike")
            key = (row["strike"],row["type"])
            require(key not in keys, "Duplicate strike")
            keys.add(key)
            number(row["oi"],count=True)
            number(row["volume"],count=True)
            number(row["oi_change"],count=True,signed=True)
        require({r["type"] for r in s["strikes"]} == {"CALL","PUT"}, "Missing option side")
    require(data["series"], "No active options series")
    return asof

def fmt(x):
    return f"{x:,.2f}".rstrip("0").rstrip(".")

def describe(s, price, count=3):
    rows = s["strikes"]
    expiry = s["expiry"]
    result = [f'{s["symbol"]} | انتهاء {expiry}']
    # Only report a total/P-C when the provider attests to full strike coverage.
    if s.get("complete") is True:
        c = sum(r["oi"] for r in rows if r["type"]=="CALL")
        p = sum(r["oi"] for r in rows if r["type"]=="PUT")
        ratio = f"{p/c:.2f}" if c else "غير متاح"
        result.append(f"OI: CALL {c:,} | PUT {p:,} | P/C {ratio}")
    else:
        result.append("التغطية جزئية؛ لا نسبة إجمالية.")
    for kind in ("CALL","PUT"):
        group = [r for r in rows if r["type"]==kind]
        for r in sorted(group,key=lambda r:(-r["oi"],r["strike"]))[:count]:
            result.append(f'{kind} {fmt(r["strike"])} | OI {r["oi"]:,} | حجم {r["volume"]:,} | تغير {r["oi_change"]:+,}')
    for key,label in (("oi_change","أكبر زيادة"),("volume","أكبر تداول")):
        r = max(rows,key=lambda r:r[key])
        if r[key]>0:
            result.append(f'{label}: {r["type"]} {fmt(r["strike"])} ({r[key]:+,} عقدًا)' if key=="oi_change" else f'{label}: {r["type"]} {fmt(r["strike"])} ({r[key]:,} عقدًا)')
    upper = sorted({r["strike"] for r in rows if r["type"]=="CALL" and r["strike"]>price and r["oi"]>0})
    lower = sorted({r["strike"] for r in rows if r["type"]=="PUT" and r["strike"]<price and r["oi"]>0},reverse=True)
    if upper:
        result.append("اهتمام علوي قريب GC: "+" ← ".join(map(fmt,upper[:3]))+"؛ متابعة مشروطة بتأكيد الاختراق.")
    if lower:
        result.append("اهتمام سفلي قريب GC: "+" ← ".join(map(fmt,lower[:3]))+"؛ متابعة مشروطة بتأكيد الكسر.")
    return "\n".join(result)

def render(data,today):
    asof=validate(data,today)
    price=data["future"]["settlement"]
    lines=["فرصة | تقرير الذهب اليومي",f"تاريخ التقرير: {today} | جلسة البيانات: {asof}",f'التحديث: {data["updated_at"]} | '+("نهائي" if data["status"]=="final" else "مبدئي"),f'{data["future"]["symbol"]} تسوية: {fmt(price)} دولار']
    daily=sorted((s for s in data["series"] if s["kind"]=="daily"),key=lambda s:s["expiry"])
    weekly=sorted((s for s in data["series"] if s["kind"]=="weekly"),key=lambda s:s["expiry"])
    monthly=sorted((s for s in data["series"] if s["kind"]=="monthly"),key=lambda s:s["expiry"])
    if today.weekday()!=5:
        lines.append(describe(daily[0],price) if daily else "بيانات الخيارات اليومية غير متاحة.")
        if not daily and weekly:
            lines.append("أقرب بديل أسبوعي (ليس عقدًا يوميًا):")
            lines.append(describe(weekly[0],price,2))
    if today.weekday()==5:
        lines[0]="فرصة | تقرير الذهب الأسبوعي"
        lines.append(f"الأسبوع المنتهي: {today-dt.timedelta(days=5)} إلى {today-dt.timedelta(days=1)}")
        lines.append(f"مناطق مراقبة الأسبوع القادم: {today+dt.timedelta(days=2)} إلى {today+dt.timedelta(days=6)}")
        if weekly:
            lines.append(describe(weekly[0],price))
        else:
            lines.append("بيانات الخيارات الأسبوعية غير متاحة.")
        if monthly:
            lines.append("تمركز شهري إضافي:")
            lines.append(describe(monthly[0],price,2))
        lines.append("التغير المعروض لآخر جلسة؛ المقارنة التراكمية الأسبوعية غير متاحة في هذه النسخة.")
    lines.extend(["","جميع المستويات تخص GC ولا تمثل سعر XAUUSD. تمركز CALL/PUT ليس اتجاه تنفيذ الشراء/البيع. المناطق للمراقبة وليست أهدافًا مضمونة أو توصية تداول.","المصدر: "+data["source_url"]])
    message="\n".join(lines)
    require(len(message.encode("utf-16-le"))//2 <= 4096,"Report exceeds Telegram message limit")
    return message

def send(message):
    token=os.environ["TELEGRAM_BOT_TOKEN"]
    require(token and ":" in token,"Missing bot token")
    body=json.dumps({"chat_id":TARGET,"text":message,"link_preview_options":{"is_disabled":True}},ensure_ascii=False).encode()
    request=Request("https://api.telegram.org/bot"+token+"/sendMessage",data=body,headers={"Content-Type":"application/json"},method="POST")
    with urlopen(request,timeout=30) as response:
        result=json.load(response)
    require(result.get("ok") is True and result.get("result",{}).get("message_id"),"Telegram did not confirm")
    print("Telegram confirmed delivery to configured destination.")

def self_test():
    today=dt.datetime.now(RIYADH).date()
    data={"exchange":"CME","product":"GC","as_of":str(today),"updated_at":dt.datetime.now(dt.timezone.utc).isoformat(),"status":"final","source_url":"https://www.cmegroup.com/market-data/daily-bulletin.html","future":{"symbol":"GCX99","settlement":100,"settlement_date":str(today)},"series":[{"kind":"daily","symbol":"TEST","expiry":str(today),"underlying":"GCX99","complete":True,"strikes":[{"type":"CALL","strike":110,"oi":2,"volume":1,"oi_change":1},{"type":"PUT","strike":90,"oi":1,"volume":1,"oi_change":0}]}]}
    assert "P/C 0.50" in render(data,today)
    data["as_of"]=str(today-dt.timedelta(days=10))
    try:
        render(data,today)
    except ValueError:
        print("Self-test passed (synthetic data, no delivery).")
        return
    raise AssertionError("Stale feed accepted")

def main():
    if "--self-test" in sys.argv:
        self_test()
        return
    if "--telegram-test" in sys.argv:
        send("فرصة | اختبار الربط التقني فقط. لا توجد توصية تداول أو بيانات سوق في هذه الرسالة.")
        return
    if os.getenv("CME_DISTRIBUTION_AUTHORIZED")!="true":
        raise ValueError("Data authorization not configured")
    today=dt.datetime.now(RIYADH).date()
    require(today.weekday()<6 or os.getenv("PUBLISH")!="true","No weekend publication")
    message=render(load_feed(),today)
    if os.getenv("PUBLISH")=="true":
        send(message)
    else:
        print("Validated feed and generated report; preview only, nothing published.")

if __name__=="__main__":
    try:
        main()
    except Exception as exc:
        # Never print request URLs, response bodies, credentials or raw market data to public logs.
        print("Report failed: "+type(exc).__name__,file=sys.stderr)
        sys.exit(1)
