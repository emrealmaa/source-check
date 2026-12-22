# Hükümler

İki tür hüküm vardır:
- **`origin`:** iddia kullanıcının kaynaklarında var mı?
- **`world`:** iddia dünya bilgisiyse web'de doğru çıkıyor mu?

**Bir bulgu ikisinden yalnızca birini alır.** Önce hangi tür iddia olduğuna karar ver:

1. **Doldurulmamış alan mı?** (`placeholder`, bkz. claims.md) → ⬜. `origin: "not_checked"`, `world: null`. Başka hüküm verme.
2. **Dünya bilgisi mi?** → yalnızca `world` hükmü ver. `origin: "not_checked"`, `source_refs: []`. Kaynaklarda olup olmadığına bakma; "notlarında yok" diye 🔴 verme, bunu `note` alanına da yazma.
3. **Kişinin kendi işi, ekibi, ürünü ya da planı mı?** → yalnızca `origin` hükmü ver, `world: null`.

## `origin` — kaynak hükümleri

Önce **bütün** kaynakları baştan sona oku, sonra hüküm ver. Bir kaynakta bulamamak "yok" demek değildir.

Her iddia için şu soruları **sırayla** sor, ilk "evet"te dur:

1. Kaynaklar bu konuda birbiriyle çelişiyor mu? → 🟡
2. Kaynakta aynı bilgi, aynı kesinlikte var mı? → 🟢
3. Kaynakta aynı bilginin **farklı bir değeri** mi var (3 yerine 4)? → 🟡
4. İddia bir taahhüt mü ya da kaynakta olmayan somut bir değer mi içeriyor (rakam, tarih, süre, tutar, kişi/kurum/ürün adı, standart kodu)? → 🔴
5. İddianın **konusu** kaynakta geçiyor mu? Belge onu genişletmiş, kesinleştirmiş ya da "yapılıyor / var" haline getirmiş → 🟡
6. Konu kaynakta hiç yok ve yapılmış ya da var olan bir şey gibi mi anlatılıyor? → 🔴
7. Konu kaynakta hiç yok, yalnızca açıklama ya da plan anlatımı → ➕

**"Konu" ne demek?** İddianın anlattığı belirli şey: o parça, o iş, o görev, o süreç. Belgenin genel konusu ya da ürünün kendisi değil. Not yalnızca "stok takip uygulaması yapıyoruz" diyorsa "raporlar panelden indirilir" iddiasının konusu (raporlama) notta **yoktur**. Not "raporlama ekranı olacak" diyorsa konu **vardır**.

### 🟢 `sourced` — kaynaklı
- **Tanım:** İddianın somut içeriği (sayı, tarih, ad, eşik) kaynakta birebir ya da anlamca aynı geçiyor.
- **Örnek:** Belge "Ekibimiz 3 kişiden oluşuyor", not "üç kişiyiz" → 🟢.
- **Sınır durumu:** Kaynakta yazılış farklı ama bilgi aynıysa 🟢'dir: "3" = "üç", "%30" = "yüzde otuz", "900.000 TL" = "900 bin TL", "~2500 TL" = "yaklaşık 2.500 TL", "kasım 2026" = "Kasım 2026" = "11/2026". `source_refs` alanına kaynaktaki yazılışı koy.
- Kesinlik değişmişse 🟢 değildir: notta plan ya da süreç olan şey belgede yapılmış ya da sürüyor görünüyorsa 🟡 ver.

### 🟡 `altered` — değiştirilmiş
- **Tanım:** Konu kaynakta geçiyor ama belge farklı söylüyor. Dört biçimi vardır:
  - **Değer farklı:** başka bir sayı, tarih, ad ya da eşik. Belge "ekip 4 kişi", not "3 kişiyiz". `note`: "Belgede 4, notta 3."
  - **Genişletilmiş:** Not "raporlama ekranı olacak", belge "raporlama ekranı satışları şube ve ürün bazında karşılaştırır".
  - **Kesinleştirilmiş:** Not "maliyeti düşürmek için yerli parça", belge "yerli parça maliyeti düşürür". Amaç, sonuç gibi yazılmış.
  - **"Yapılıyor / var" haline getirilmiş:** Not "bayilerle anlaşma süreci", belge "bayilerle anlaşmalar yapılmaktadır".
- `source_refs` alanına konunun geçtiği kaynak metnini, `note` alanına neyin eklendiğini ya da değiştiğini yaz.
- **Kaynaklar çelişiyorsa:** Bir kaynak "3 kişi", diğeri "4 kişi" diyorsa, belge hangisini yazarsa yazsın hüküm 🟡'dir. **İki kaynağı da** `source_refs` içine koy ve `note` alanına "Kaynakların birbiriyle çelişiyor." yaz. Burada 🟢 verme, çünkü kullanıcının hangisinin doğru olduğuna karar vermesi gerekir.
- **Sınır durumu:** Belge kaynağı yuvarlıyor ya da genelliyorsa ("yaklaşık 3 ay" ↔ "Mart sonuna kadar") ve bunun aynı bilgi olduğundan emin değilsen 🟡 ver ve farkı `note` alanında söyle. **Emin değilsen 🟡**: 🔴 değil, 🟢 de değil.

### 🔴 `fabricated` — uydurulmuş olabilir
- **Tanım:** Kaynaklarda yok **ve** şu üçünden birine giriyor:
  - **a) Somut değer:** rakam, tarih, süre, tutar, kişi, kurum ya da ürün adı, standart kodu. Konu kaynakta geçse bile, o ölçünün kaynakta **hiçbir değeri** yoksa 🔴. Kaynakta **aynı ölçünün başka bir değeri** varsa (aynı oran, tarih, tutar, kapasite; birimi farklı olsa bile) bu 🔴 değil, 🟡'dir: aşağıdaki "değer mi değişmiş?" sınır durumuna bak.
  - **b) Yapılmış ya da var olan bir şey,** konusu kaynakta hiç geçmiyorsa: tamamlanmış ya da süren bir iş, ulaşılmış bir sonuç, sahip olunan bir belge, uyum ya da ortaklık. "ISO 9001'e uygundur", "testlerde arıza görülmedi". Konu kaynakta geçiyorsa 🟡.
  - **c) Taahhüt:** `claim_type: "commitment"`. Konu kaynakta geçse bile, taahhüdün kendisi yoksa 🔴.
- **Örnek:** Belge "11/2027'ye kadar 12 okulda eğitim ve en az 4 okuldan referans yazısı"; notlarda okul sayısı, referans yazısı ya da bu tarih yok → 🔴.
- **Sınır durumu: konu var, içerik yok.** Kaynakta konu genel olarak geçiyor ama somut değer yoksa ("kilometre taşlarını henüz netleştirmedik", "pilot yapacağız") belgedeki somut sayı ya da tarih yine 🔴'dir. Kaynak bunu söylemiyor, AI eklemiş olabilir. `note` alanına kaynakta konunun nasıl geçtiğini yaz.
- **Sınır durumu: değer mi değişmiş, yoksa hiç mi yok?** 🔴 vermeden önce kaynakta aynı ölçüyü ara: tablolar, grafik açıklamaları, projeksiyonlar dahil. Bulursan hüküm 🟡'dir; `source_refs` alanına o satırı koy, `note` alanına iki değeri yaz ("Belgede %72, kaynakta %31 (2026 tahmini)."). Değer ne kadar abartılmış olursa olsun (%300 ↔ %12, 40 terawatt ↔ 9.000 GW) aynı ölçüyse 🟡'dir. Kaynakta o ölçü hiç yoksa (ör. belgedeki ürün, teknoloji ya da fon kaynakta hiç geçmiyor) 🔴.
- **Sınır durumu: kısmen kaynaklı.** Bileşik bir iddianın bir kısmı kaynakta var, bir kısmı yoksa olmayan kısma bak: somut değer ya da taahhütse 🔴 ver ve `note` alanında hangi kısmın kaynaksız olduğunu yaz; değilse konu kaynakta geçtiği için 🟡 ver.
- 🔴'de `source_refs` boş olmalıdır.
- **`nearest` (isteğe bağlı):** AI'ın bu iddiayı kaynaktaki hangi cümleden türetmiş olabileceğini gösterir: `{"source": "notlarim.txt", "quote": "...", "change": "..."}`. Yalnızca 🔴 ve ➕ bulgularda ve `sources_provided: true` iken kullanılır.
  - Kaynakta aynı konuyu anlatan bir cümle varsa koy; yoksa koyma. Yakın görünen ama başka konuyu anlatan cümleyi zorlama.
  - `quote` kaynaktan kelimesi kelimesine kopyalanır. Uydurma, kısaltma ya da birleştirme yok.
  - `change` en fazla ~200 karakter, belgenin dilinde: kaynakta ne varmış, belgede ne olmuş (ör. "birkaç" 10 olmuş, plan yapılmış gibi yazılmış).
  - **Hükmü değiştirmez.** `nearest` "kaynağın var" demek değildir: hüküm 🔴 kalır ve `source_refs` boş kalır. Raporda bu "en yakın not" diye gösterilir.
- 🔴 bir suçlama değildir, "kaynaklarında bulamadım" demektir. `note` alanında bunu nötr bir dille yaz.

### ➕ `elaborated` — eklenmiş ayrıntı
- **Tanım:** Konusu kaynaklarda **hiç geçmeyen** ve 🔴'ye girmeyen ekleme: özellik, satış kanalı, risk önlemi, gider kalemi anlatımı.
- **Örnek:** Not yalnızca "stok takip uygulaması yapıyoruz", belge "Raporlar panelden indirilir" → ➕.
- **🔴 (b) ile farkı:** Cümlenin geniş zamanda olması onu "var olan bir şey" yapmaz. Ürünün nasıl çalışacağını anlatıyorsa ➕. Dışarıdan biri "bunu kanıtla" diye belge, kayıt ya da ölçüm isteyebiliyorsa (standarda uyuyor, test edildi, ortaklık var) 🔴.
- **🟡 ile farkı:** Konu kaynakta geçiyorsa ➕ verme, 🟡 ver.
- Aynı paragraf ya da tablo satırında yan yana duran ➕ ayrıntıları tek bulguda topla.
- ➕'da `source_refs` boş olmalıdır. Taahhüt ➕ olamaz.

### ⚪ `not_checked` — kontrol edilemedi
- **Tanım:** Kaynak verilmedi (`sources_provided: false`). Bu durumda **her** bulgu `not_checked` olur. Hiçbir bulgu 🔴, 🟡, ➕ ya da 🟢 olamaz.
- Kaynak verildiğinde `not_checked` yalnızca doldurulmamış alanlarda (⬜) ve dünya bilgisinde (`world` dolu) kullanılır. Diğer her iddia 🟢, 🟡, 🔴 ya da ➕ olmalıdır.

## `world` — web hükümleri

Sadece dünya bilgisi iddialarında kullanılır: istatistik, pazar verisi, yönetmelik ve program kuralı, kamuya açık kurum bilgisi, program ve kurum nitelemeleri ("hibe", "geri ödemesiz", "%X destek"; bkz. claims.md). Kişinin kendi ekibi, ürünü, maliyeti ya da planı dünya bilgisi değildir (`world: null`). Taahhütler de dünya bilgisi değildir.

Sınır durumu: "Ürünümüz ISO 9001'e uygundur" kişinin kendi ürününe dair bir iddiadır → `origin`. "ISO 9001 bir kalite yönetim standardıdır" dünya bilgisidir → `world`.

### ✅ `verified` — doğrulandı
- **Tanım:** Açtığın güvenilir bir sayfa iddiayı destekliyor.
- **Zorunlu:** `web_sources` içinde en az bir URL. **Linksiz ✅ yasaktır.** Hafızandan bildiğin bir şey için ✅ verme.
- **Örnek:** "Türkiye'nin nüfusu 85 milyonun üzerindedir" + TÜİK ADNKS bülteni linki → ✅.

### ❌ `false` — yanlış
- **Tanım:** Güvenilir bir kaynak iddiayla açıkça çelişiyor.
- **Zorunlu:** `web_sources` ve `correction` (doğrusu, kısaca).
- **Sınır durumu:** Kaynaklar arasında küçük fark varsa (yuvarlama, farklı yıl) ❌ değil ✅ ver ve `note` alanında farkı söyle. Ciddi bir fark yoksa ❌ verme.

### ❓ `not_found` — bulunamadı
- **Tanım:** En fazla 3 aramada güvenilir bir doğrulama ya da yalanlama bulunamadı ya da emin değilsin.
- ❓, "yanlış" demek değildir.

## Hızlı karar tablosu

| Kaynakta… | Hüküm |
|---|---|
| Aynı bilgi, aynı ya da farklı yazılışla | 🟢 sourced |
| Aynı bilgi ya da aynı ölçü, farklı değer (ne kadar farklı olursa olsun) | 🟡 altered |
| Konu var; belge genişletmiş, kesinleştirmiş ya da "yapılıyor / var" yapmış | 🟡 altered |
| Konu var; ama o ölçünün hiçbir değeri ya da belgedeki taahhüt yok | 🔴 fabricated |
| Kaynaklar kendi arasında çelişiyor | 🟡 altered (iki kaynak da `source_refs` içinde) |
| Benzerlik var ama emin değilsin | 🟡 altered |
| Konu hiç yok; somut değer, yapılmış/var olan bir şey ya da taahhüt | 🔴 fabricated |
| Konu hiç yok; yalnızca açıklama | ➕ elaborated |
| Hiç kaynak verilmedi | ⚪ not_checked |
| Bakılmaz: doldurulmamış alan | ⬜ `placeholder` + not_checked |
| Bakılmaz: dünya bilgisi | not_checked + ✅ / ❌ / ❓ |
