# Neler iddia sayılır?

Bir **iddia**, doğruluğu kontrol edilebilen somut bir bilgidir. Kullanıcı bunu söylemediyse belgeye AI eklemiş olabilir.

## Önce belgeyi anla

İddia çıkarmadan önce belgenin tamamını bir kez oku ve şu özeti yaz. Hükümleri verirken buna dön:

- **Tür ve okuyucu:** ne belgesi, kim okuyacak, okuyunca ne yapması isteniyor?
- **Konu:** tek cümleyle belge ne hakkında?
- **Ana mesaj:** yazan, okuyucunun neye inanmasını istiyor?
- **Yazan:** kim anlatıyor (kişi, ekip, kurum) ve işin neresinde (fikir, yapım, satış)?

Özet belgenin söylediğinden çıkar; senin tahminin değildir. Konu belgeden anlaşılmıyorsa bunu kullanıcıya söyle, uydurma.

## Kişisel bilgiler

Yazanın ya da ekibin hayatına ve geçmişine dair, yalnızca kendilerinin bilebileceği bilgilerdir: okul ve bölüm, eski işler ve projeler, ödüller, kurslar, hobiler, aile, birlikte çalışma süresi, kiminle ne zaman görüşüldüğü.

- Belgenin konusuyla ilgisiz görünmeleri normaldir. Kişiyi tanıtırlar; konudan sapma ya da çelişki sayma.
- Hükümleri değişmez: kaynakta yoksa ve somutsa 🔴, çünkü AI bir özgeçmişe olmayan bir ödül de ekleyebilir. Ama `note` alanı "Kişisel bilgi:" (EN: "Personal detail:") ile başlar ve `suggestion` "Doğruysa kalsın, değilse sil." (EN: "Keep it if it's true; remove it if not.") olur.
- İnsanlar bunları genelde not almaz. Kaynak isteme; rapordan sonra tek soruda topluca sor (SKILL.md, 7. adım).
- Kişisel bilgi belgenin başka bir yeriyle ya da kaynakla çelişiyorsa bu, normal bir çelişki ya da 🟡'dir.
- Ürün, müşteri, satış, ölçüm ve plan bilgileri kişisel bilgi değildir.

## İddia türleri (`claim_type`)

| Tür | Ne | Örnek |
|---|---|---|
| `commitment` | Gelecekte bir şey yapma, bir sonuca ulaşma ya da bir eşiği tutturma sözü | "11/2027'ye kadar 12 okulda eğitim", "We will onboard 3 pilot customers by Q3" |
| `number` | Kişinin kendi işine dair sayı ya da tutar | "ekip 4 kişi", "prototip maliyeti 2.500 TL", "1.200 kullanıcımız var" |
| `date` | Geçmişte olmuş bir olayın tarihi | "Şirket Mart 2025'te kuruldu", "prototip Kasım 2026'da tamamlandı" |
| `entity` | Kişi, kurum, şirket, ürün, ortaklık, ödül adı | "ODTÜ Teknokent'te yer alıyoruz", "X Hastanesi ile iş birliği yaptık" |
| `statistic` | Dünyaya dair istatistik ya da pazar verisi | "Türkiye'de 65 yaş üstü nüfus 9 milyonu aştı", "pazar yıllık %12 büyüyor" |
| `regulation` | Kanun, yönetmelik, standart, program kuralı atfı | "KVKK 6. madde uyarınca", "program kuralına göre destek üst limiti 1 milyon TL'dir" |
| `placeholder` | Doldurulmamış şablon alanı (aşağıya bak) | "[Şirket Adı]", "[Hedef kapasite, örn. 200 adet/ay]", "Tutar: ____" |
| `other` | Yukarıdakilere girmeyen somut ve kontrol edilebilir bilgi; ürün özelliği, tasarım gerekçesi ve risk önlemi anlatımı | "ürün CE belgelidir", "3 dilde hizmet veriyoruz", "raporlar panelden indirilir" |

Hem kişinin kendi işine dair hem de dünya bilgisi olan bir iddia varsa (ör. "pazarın %5'ini alacağız") daha riskli olan türü seç: taahhütse `commitment`.

## Doldurulmamış alanlar (`placeholder`)

Belgenin kullanıcıya "burayı sen doldur" dediği yerler iddia değildir, uydurma da sayılmaz:

- ne yazılacağını söyleyen parantezler: "[Şirket Adı]", "[Bayi Sayısı]"
- "örn." / "e.g." ile örnek değer verilen alanlar: "[Hedef kapasite, örn. 200 adet/ay]"
- boş bırakılmış alanlar: "____", "…… TL", "TBD", karşısı boş form satırı

**Boşluk olmayan parantezler:** Parantezin içinde "örn." olmadan kesin bir değer yazıyorsa ("[Mart–Mayıs]", "[24 Ay]") o yer doldurulmuştur. Boşluk değil, normal içeriktir ve iddia olarak değerlendirilir. "[1]" gibi kaynakça numaraları ve alıntı içi açıklamalar da alan değildir. Normal cümledeki "örn." de alan değildir ("toplu taşıma, örn. metro, kullanılır").

Kurallar:
- **Her alan ayrı bir bulgudur** ve `quote` yalnızca alanın kendisidir (parantezleriyle birlikte). Aynı alan tabloda birkaç satırda geçiyorsa her satır için ayrı bulgu yaz. Rapor bunları bölüm bölüm tek satırda toplar.
- `claim_type: "placeholder"`, `origin: "not_checked"`, `world: null`, `source_refs: []`. Örnek değer için taahhüt ya da 🔴 yazma.
- **Boşluk cümleyi yutmaz.** Alanı yazdıktan sonra cümlenin ya da tablo satırının geri kalanını ayrıca, normal kurallarla değerlendir. Geri kalanda takvim, süre, ay aralığı, adet, eşik ya da teslim edilecek bir çıktı varsa bu bir `commitment` olur. Örnek: "Ayda [örn. 200] adet üretilecek, ilk parti 5 bayiye verilecek. [Mart–Mayıs]" → "[örn. 200]" bir `placeholder`; cümlenin kendisi "5 bayi" ve "Mart–Mayıs" yüzünden bir `commitment`. `note` alanında yalnızca kesin yazılmış kısımları kaynaksız say, örnek değeri sayma.

## Program ve kurum nitelemeleri

Belge kamuya açık bir programı, kurumu ya da desteği niteliyorsa ("hibe", "geri ödemesiz", "faizsiz kredi", "%75 destek", "üst limiti 2 milyon TL") bu niteleme **ayrı bir dünya bilgisi iddiasıdır**:

- `claim_type: "regulation"`, yalnızca `world` hükmü alır ve web'de programı yürüten kurumun güncel sayfasından kontrol edilir.
- Programın adı ve "bu programa başvuruyoruz" bilgisi ayrı bulgudur ve normal `origin` hükmü alır. Ada verilen 🟢, nitelemenin kontrol edildiği anlamına gelmez.
- Niteleme belge başlığında, form adında ya da altbilgide geçse de iddiadır. Hangi programdan söz edildiğini belgenin geri kalanından çıkar.
- Aynı niteleme birçok yerde geçiyorsa tek bulgu yaz, diğer yerleri `note` alanında say.

## Belge içi çelişkiler

Bütün iddiaları çıkardıktan sonra belgeyi **baştan sona bir kez daha, yalnızca bunun için** oku. İki yer aynı anda doğru olamıyorsa ya da biri diğerini boşa çıkarıyorsa `contradictions` listesine yaz. Bunun için kaynak gerekmez.

Belgede geçen her iş, ürün, kişi grubu ve tutar için "başka nerede geçiyor, orada ne diyor?" diye sor ve altı eksenin hepsine bak:

| Eksen | Soru | Örnek |
|---|---|---|
| Durum | Aynı iş bir yerde bitmiş, başka yerde sürüyor ya da başlamamış mı? | "uygulama mağazada" ↔ "uygulamanın kodlanmasına başlanacak" |
| Tarih ve sayı | Aynı bilgi her yerde aynı mı? Toplam, kalemlere uyuyor mu? | "8 gönüllü" ↔ "5 gönüllüyle" |
| Kavram ve kapsam | Aynı şey başka bir şey olarak mı anlatılıyor? "Yok / gerekmiyor" denen şey başka yerde var mı? | "yalnızca web üzerinden" ↔ "iOS uygulamasının yayımlanması" |
| Kesinlik | Bir yerde koşulsuz söz, başka yerde koşullu ya da belirsiz mi? | "ikinci şubeyi açacağız" ↔ "kredi çıkmazsa şube açılmayacak" |
| Varsayım | Bir hesabın dayandığı koşul, belgenin kendi planında sağlanıyor mu? | "maliyet tam dolu sınıfa göre" ↔ "ilk yıl sınıfların yarısı dolacak" |
| Konu | Bir bölüm belgenin ana mesajından kopuyor mu? | aşağıdaki "Konudan sapma" bölümü |

- İki alıntı da belgeden birebir kopyalanır, ikisinin de konumu yazılır. `note` hangi eksen olduğunu ve neden çeliştiklerini bir cümleyle söyler.
- Yalnızca gerçek çelişkileri yaz. Şunlar çelişki değildir: aynı bilginin daha ayrıntılı tekrarı, üslup farkı, zaman içindeki değişim ("6 kişiyle başladık, şimdi 15"), risk bölümündeki yedek plan (ana planda aynı iş için koşulsuz bir söz yoksa).
- Çelişen iddia `findings` içinde kendi hükmünü ayrıca alır. Çelişkiyi yalnızca `note` alanında bırakma; kısa satırlarda `note` görünmez.

### Uzun belgede geçiş tablosu

Metin yaklaşık 1.500 kelimeden uzunsa çelişkiler birbirinden sayfalarca uzakta durur ve okurken gözden kaçar. `contradictions` listesini yazmadan önce `<belge-adı>.gecisler.md` dosyasını oluştur. Her satır bir konudur:

`| Konu | Geçtiği her yer: konum + oradaki ifade | Uyumlu mu? |`

Konumun yanına belgedeki ifadeyi **çift tırnak içinde, birebir** yaz (en az 8 karakter). Atlanan yerler bu alıntılardan bulunur.

Satırları şu altı listeden topla; her listeyi bitirmeden sonrakine geçme:

1. **Takvimdeki her iş.** Takvim, plan ya da kilometre taşı tablosundaki her satır için: aynı iş metinde, görev tablosunda ve hedeflerde hangi tarihle geçiyor? "Ay 3", "ilk yıl", "sonrasında" gibi göreli zamanları takvim tarihine çevir.
2. **Her sayılı hedef ve sayım.** Kaç kişi, kurum, görüşme, adet, tutar? "2–3" ile "en az 3", "çoğu" ile "hepsi" farklıdır.
3. **Yapılan ya da sürecek her iş.** Her geçtiği yerde durumu ne: başlanmadı, başladı, sürüyor, bitti, denendi?
4. **Mutlak sözler.** "Yalnızca", "hiç", "hepsi", "yok", "her zaman", "dahil", "hariç" geçen her cümle: başka bir yer bunu bozuyor mu?
5. **Her söz.** Başka yerde koşulu ya da şüphesi var mı?
6. **Her hesap ve puan.** Dayandığı adet, tarih ve koşul belgenin planıyla uyuşuyor mu? Puan ölçeğinin tanımı metindeki anlatımla uyuşuyor mu?

Her satırın geçtiği yerleri hafızadan yazma: konunun anahtar kelimelerini metin dosyasında ara (Grep) ve bütün sonuçları satıra koy. Kelimenin eş anlamlılarını da ara. "Uyumlu mu?" sütunu "hayır" olan her satır `contradictions` listesine girer.

### Konudan sapma

Özetteki konu, okuyucu ve ana mesajla her bölümü karşılaştır. Bölüm **başka bir ürünü, işi, hedefi ya da kitleyi** belgenin kendi işiymiş gibi anlatıyorsa bu bir sapmadır. AI uzun belgelerde böyle parçalar ekleyebilir.

- `contradictions` listesine yaz: `a` belgenin konusunu ya da amacını söyleyen cümle, `b` sapan cümle. `note`: "Konu: belge … anlatıyor, bu bölüm … anlatıyor."
- Aynı sapmanın bütün cümleleri tek kayıttır. İçindeki somut iddialar `findings` içinde ayrıca hüküm alır.
- Şunlar sapma değildir: kişisel bilgiler, rakiplerin anlatımı, pazar bilgisi, aynı ürünün yeni kitleye ya da yeni özelliğe genişlemesi.

## Taahhüt kalıpları

Bunlardan biri varsa ve cümle somut bir sayı, tarih, adet, kurum ya da eşik içeriyorsa `commitment` olarak işaretle:

- Türkçe: "…'e kadar", "…'a kadar", "… tarihine kadar", "…yapılacak", "…edilecek", "…ulaşılacak", "…hedefliyoruz", "…planlıyoruz", "en az …", "en fazla …", "… altında kalması", "… üzerinde olması", "…'sinin … demesi", kilometre taşı ve iş paketi tablolarındaki çıktı ve başarı ölçütü satırları; kalkınma ajansı ve KOSGEB formlarındaki "performans göstergesi", "çıktı göstergesi", "sonuç göstergesi", "başarı ölçütü", "hedef değer" başlıkları altındaki değerler
- İngilizce: "by Q3", "by 2027", "within 6 months", "we will…", "we aim to…", "we plan to…", "at least…", "no more than…", "below/under…", "target:", "milestone:", "KPI:", "deliverable:"

**Kilometre taşı tablosundaki her somut satır bir taahhüttür**, fiil olmasa bile ("04/2029: 60 adetlik ilk üretim"). Satırın takvimi, çıktısı ya da ölçütlerinden en az biri kesin yazılmışsa satır somuttur, diğerleri boşluk olsa bile. Hepsi doldurulmamış alansa alanları `placeholder`, kalan iş tanımını `other` olarak yaz. Bir satır tek taahhüttür: işi, çıktısı ve takvimi birlikte.

Bileşik taahhüdü bölme: Tek bir madde ya da cümlede birden çok hedef varsa ("7 mağazayla anlaşma ve 350 ürün; kargo giderinin 90 TL altında kalması") hepsi **tek bulgu** olur ve `quote` maddenin tamamını içerir. Maddenin bir kısmı kaynakta var, bir kısmı yoksa, olmayan kısım hükmü belirler (bkz. verdicts.md) ve `note` alanında hangi kısmın kaynaksız olduğunu yaz.

## İddia sayılmayanlar

Bunlar için bulgu yazma:

- Genel niyet ve değer cümleleri: "Kullanıcı deneyimini ön planda tutuyoruz.", "Sürdürülebilir büyümeyi hedefliyoruz." (sayı, tarih, ad yoksa)
- Görüş ve değerlendirme: "Bu alanda büyük bir ihtiyaç var.", "Ürünümüz yenilikçidir."
- Belgenin kendi yapısına dair ifadeler: "Aşağıdaki tabloda…", "Bölüm 3'te anlatıldığı gibi…"
- Form başlıkları, soru metinleri ve şablon açıklamaları (formu dolduran yazmamışsa). Doldurulmamış alanlar ile program ve kurum nitelemeleri bu istisnaya girmez.
- Aynı iddianın belgede tekrarı: ilk geçtiği yeri bulgu yap, `note` alanında diğer yerleri say.

Sınır durumu: "Pazar hızla büyüyor" görüştür. "Pazar yılda %12 büyüyor" ise `statistic` olur.

## Çıkarma yöntemi

Önce belge özetini yaz (yukarıda). Sonra:

1. Metni bölümlere ayır (`[s.N | Başlık]` işaretleri, başlıklar ya da numaralı maddeler).
2. Her bölümü sırayla oku ve bölümdeki iddiaları listele. Bir bölümü bitirmeden sonrakine geçme.
3. Doldurulmamış alanları `placeholder` olarak ayır.
4. Program ve kurum nitelemelerini (başlıklar dahil) ayrı bulgu yap.
5. Tablo satırlarını da oku. Kilometre taşları, bütçe ve iş paketi tabloları en riskli yerlerdir.
6. `quote` belgeden birebir kopyalanır. Kullanıcı raporda gördüğü alıntıyı belgede arayıp bulabilmelidir.
7. En sonda belgeyi yeniden oku; altı eksende çelişkileri ve konudan sapmaları ara.
