import sys, time, json, urllib.request, urllib.parse
sys.path.insert(0, r"C:\Users\TESST\Desktop\math-gp\stream")
import mc
F = mc.FUZE.cmd
def say(t, c="gold"):
    F("tellraw @a " + json.dumps({"text": t, "color": c, "bold": True}, ensure_ascii=False))
    F("title @a actionbar " + json.dumps({"text": t, "color": c, "bold": True}, ensure_ascii=False))
def ev(kind, name, **kw):
    q = urllib.parse.urlencode(dict(kind=kind, name=name, **kw))
    urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8770/oyun_test?" + q, method="POST"), timeout=5)
while "YTMuzalix" not in F("list"):
    time.sleep(3)
time.sleep(8)
say("DENEME TURU BAŞLIYOR! Sahte izleyicilerle oynuyoruz.")
time.sleep(5)
say("ADIM 1: İzleyiciler yorum yazınca şehirde adlarıyla köylü olarak doğar.", "yellow")
for n in ("Ahmet", "Mehmet", "Ayse", "Zeynep"):
    ev("comment", n, text="selam"); time.sleep(1.5)
time.sleep(4)
say("Mini haritadaki noktalar onlar. Git birini KILIÇLA öldür!", "yellow")
time.sleep(25)
say("ADIM 2: Ahmet senin koordinatını tahmin edip füze attı. Yere kırmızı işaret düşer, KAÇ!", "red")
p = [float(v) for v in __import__("re").findall(r"(-?[\d.]+)d", F("data get entity YTMuzalix Pos"))[:3]]
ev("comment", "Ahmet", text=f"{int(p[0]) + 15} {int(p[2]) + 10}")
time.sleep(12)
say("ADIM 3: Iskalayınca ne kadar uzağa düştüğü sohbete yazar (sıcak-soğuk).", "yellow")
time.sleep(8)
say("ADIM 4: Mehmet 1 coin hediye attı: KONUMUN ekrana yazıldı!", "light_purple")
ev("gift", "Mehmet", coins=1)
time.sleep(14)
say("ADIM 5: Ayse 'destek' yazdı: 30 sn KALKAN. Yakına düşen füze havada patlar.", "aqua")
ev("comment", "Ayse", text="destek")
time.sleep(6)
say("ADIM 6: Zeynep 'saldır' yazdı: karakteri vahşiye dönüşüp sana koşuyor. Kılıçla kes!", "red")
ev("comment", "Zeynep", text="saldır")
time.sleep(25)
say("DENEME BİTTİ! Üstteki çubuk: kalplerin, süre ve avladığın kişi sayısı. 3 can biterse YAKALANDIN.", "gold")
print("demo bitti")
