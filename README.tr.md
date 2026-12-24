# source-check

**AI'ın belgene senin haberin olmadan eklediği şeyleri bulur, içindeki bilgileri de internetten doğrular.**

[![Latest release](https://img.shields.io/github/v/release/emrealmaa/source-check)](https://github.com/emrealmaa/source-check/releases/latest) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

[English README](README.md)

Hibe başvurusu, rapor, CV gibi AI yardımıyla yazılmış belgeler için bir Claude skill'i. Belgedeki her somut iddiayı senin kaynaklarınla karşılaştırır ve rapor verir. Belgeye dokunmaz.

**Claude Code'a kur** ([diğer yollar](#kurulum)):

```
/plugin marketplace add emrealmaa/source-check
/plugin install source-check@source-check
```

## Neden

AI bir destek başvurusunu yazmana yardım ederken senin hiç vermediğin taahhütler yazabilir. Resmi bir formda bunlar senden beklenebilecek sözlerdir.

**Notlarında yazan:**

> Kilometre taşlarını henüz netleştirmedik, sonra konuşacağız.

**AI'ın belgeye yazdığı:**

> 03/2028'e kadar 25 saha ziyareti ve en az 6 kurumdan ön sipariş.

**source-check raporu:**

![Dört uydurma taahhüdün kırmızı işaretlendiği rapor](docs/demo.png)

Bu rapor [`evals/cases/bigg-ornek`](evals/cases/bigg-ornek) klasöründeki sentetik test vakasından. Rapor belgenin dilinde yazılır (Türkçe ya da İngilizce).

## İşaretler

| İşaret | Anlamı |
|---|---|
| ⚠️ | Taahhütler, her zaman en üstte |
| ⬜ | Doldurulmamış şablon alanı |
| 🔴 | Uydurulmuş olabilir: kaynaklarında yok |
| ↔ | Belgenin iki yeri birbiriyle çelişiyor ya da bir bölüm belgenin konusundan kopuyor |
| 🟡 | Değiştirilmiş: kaynağında farklı ya da daha az kesin |
| ❌ ❓ ✅ | Web kontrolü: yanlış, doğrulanamadı, doğrulandı (her zaman linkli) |
| ➕ | Kaynaklarında konusu geçmeyen ek ayrıntı |
| ⚪ | Kontrol edilemedi, ör. kaynak vermediğin için |
| 🟢 | Kaynaklı |

**🟢 "doğru" demek değil,** "kaynağın var" demek. Notun yanlışsa belge de yanlıştır.

**Önce belgenin bütününü anlar:** konusu ne, kim okuyacak, ne anlatmak istiyor. Kaynağı olmayan kişisel bilgileri (okul, eski projeler, ödüller) sonda tek soruda toplar; hepsini birlikte onaylarsın.

**Yalnızca tutarlılık mı önemli?** "Kaynakta olmaması sorun değil, sadece çelişki var mı bak" de. Rapor kaynaksız iddiaları göstermez.

## Kurulum

### Claude Code

Eklenti olarak, Claude Code içinde:

```
/plugin marketplace add emrealmaa/source-check
/plugin install source-check@source-check
```

Bu yol son yayınlanan sürümü kurar, `main`'deki yayınlanmamış işleri değil. Yalnızca skill gelir; [yükleme sayfası](#yükleme-sayfası) için repoyu klonla.

Ya da git ile; bu yol `main`'i alır. Windows (PowerShell):

```powershell
git clone https://github.com/emrealmaa/source-check "$HOME\.claude\skills\source-check"
py -m pip install python-docx pypdf
```

macOS / Linux:

```bash
git clone https://github.com/emrealmaa/source-check ~/.claude/skills/source-check
python3 -m pip install python-docx pypdf
```

İki Python paketi yalnızca `.docx` ve `.pdf` okumak için gerekir; eklentiyle kurduysan `pip` satırını ayrıca çalıştır. Skill görünmezse `/reload-skills` çalıştır.

### claude.ai

1. **Settings > Capabilities** altında kod çalıştırmayı aç.
2. [Son sürümden](https://github.com/emrealmaa/source-check/releases/latest) `source-check.zip` dosyasını indir.
3. **Plugins > Add > Upload plugin** yolundan ZIP'i yükle. Kenar çubuğunda hâlâ **Customize** görünüyorsa **Customize > Skills > + > Create skill > Upload a skill** yolunu kullan.

## Uydurma bir örnekle dene

Kurduktan sonra bunu Claude'a yapıştır. Kendi belgene ihtiyacın yok:

```text
source-check ile bu başvuru metnini notlarımla karşılaştır.

NOTLARIM:
- 3 kişiyiz, hepimiz Ankara'dayız.
- Prototip başına maliyet ~2500 TL tuttu.
- Kilometre taşlarını henüz netleştirmedik, sonra konuşacağız.

BAŞVURU METNİ:
Girişim ekibi 3 kişiden oluşmaktadır ve ekip Ankara'da çalışmaktadır.
Prototip maliyeti cihaz başına yaklaşık 2.500 TL'dir.
03/2028'e kadar 25 saha ziyareti ve en az 6 kurumdan ön sipariş.
```

Son cümleyi 🔴 olarak işaretlemesi gerekir. Örneğin tamamı [`evals/cases/bigg-ornek`](evals/cases/bigg-ornek) klasöründe.

## Kullanım

Claude'a belgeyi ve belgeyi neye dayanarak yazdığını ver, sonra sor:

- "basvuru.docx'i AI'a yazdırdım, notlarımda olmayan bir şey eklemiş mi? Notlarım notlar.txt."
- "Göndermeden önce bu raporu kontrol et."

Notlar, eski belgeler, e-postalar ve o anki sohbet kaynak sayılır. Hiç kaynak vermezsen sadece web kontrolü yapar ve bunu raporda belirtir.

`.docx`, `.pdf`, `.md`, `.txt` ve yapıştırılmış metni okur. Metin katmanı olmayan taranmış PDF'ler desteklenmez; yalnızca bazı sayfalar taranmışsa hangilerini kontrol edemediğini söyler.

## HTML rapor

Markdown raporun yanında skill, tarayıcıda internetsiz açılan tek bir HTML dosyası da üretir. Belgen çizgili bir defter sayfası olarak görünür, bulgular üzerinde işaretlidir. Bir işarete tıklayınca kanıtı görürsün: iddia hangi nottan türetilmiş gibi duruyor ve ne değişmiş. Bir halka belgenin ne kadarının kaynaklı olduğunu gösterir, başlık bakman gereken yerlerin sayısını söyler.

![HTML rapor: işaretli iddiaların ve kaynaklara giden iplerin olduğu defter sayfası](docs/demo-html.png)

Bunu Claude senin yerine çalıştırır. Kullandığı komut:

```powershell
py scripts/render_report.py findings.json rapor.md --text belge.text.txt --html rapor.html --sources notlar.txt
```

`--text`, `scripts/extract_text.py <dosya> --out belge.text.txt` ile kaydedilmiş belge metnidir. `--sources` en sona yazılır; birden fazla dosya alır. Claude'un verdiği bir alıntı kaynak dosyanda bulunamazsa script uyarı basar ve HTML'de o "en yakın not" gösterilmez. Dosya hiçbir ağ isteği yapmaz.

## Yükleme sayfası

Claude ile kendin konuşmak istemezsen küçük bir yerel sayfa çalıştırabilirsin. Sayfa git klonuyla gelir, eklentide ve ZIP'te yoktur:

```powershell
py scripts/app.py
```

Tarayıcıda açılır. Belgeyi ve kaynaklarını bırak, düğmeye bas; HTML rapor aynı pencerede açılır. Durdurmak için terminalde Ctrl+C'ye bas.

![Yükleme sayfası: solda belge ve kaynaklar, kontrol sürerken ilerleme adımları](docs/demo-app.png)

- **Gereksinim:** Claude Code doğrudan (native) kurulu ve giriş yapılmış olmalı. Windows'ta npm'in `.cmd` kısayolu desteklenmez.
- **Dosyalar nerede:** her kontrol `~/.source-check/runs` altında kendi klasörüne konur. Başka bir yer için `SOURCE_CHECK_HOME` ayarla.
- **Kim açabilir:** sayfa yalnızca bu bilgisayarda dinler. Ağındaki başka cihazlar ulaşamaz.
- **Maliyet ve süre:** her kontrol kendi Claude kullanımından harcar, uzun belgede epey harcayabilir. Kısa belge birkaç dakika sürebilir. Gerçek bir denemede 28 sayfalık belge ve 20 kaynak yaklaşık 20 dakika sürdü, 120 bin token harcadı. Kontrol 60 dakikada durdurulur.
- **Claude arkada ne yapabilir:** yalnızca o kontrolün klasöründeki dosyaları okuyup yazar ve web'de arar. Komut çalıştıramaz, başka dosyalara bakamaz, bağlı hesaplarını kullanamaz.
- **Sınırlar:** 1 belge ve en fazla 20 kaynak, dosya başına 25 MB, `.docx`, `.pdf`, `.md` ya da `.txt`. Metin katmanı olmayan taranmış PDF, Claude çalışmadan reddedilir.
- **Web doğrulaması:** Claude, bilgileri doğrulamak için belgenin kısa parçalarıyla yalnızca web araması yapar. Web sayfası açma aracı (WebFetch) kapalıdır, böylece belgeye gizli talimat konsa bile Claude kaynak içeriğini bir siteye gönderemez. Arama sorguları arama motoruna gider; çok gizli bir belgeyi kontrol ediyorsan bunu göz önünde bulundur. Bu yüzden bazı bilgiler ❓ doğrulanamadı çıkabilir.

## Yapmadıkları

- Metni yeniden yazmaz, düzeltmez, üslubunu değiştirmez
- Yazım ve dilbilgisi kontrolü yapmaz
- İçeriğin iyi olup olmadığını puanlamaz
- Kaynak vermediysen hiçbir şeye "uydurma" demez

Kontrolü bir AI modeli yapar; gözden kaçırabilir ve sonuçlar koşudan koşuya değişebilir. Belgeyi göndermeden önce işaretlenen yerleri kendin oku.

## Geliştirme

```powershell
py -m pip install -r requirements.txt
py -m pytest
py evals/score.py evals/cases/<vaka> <findings.json>
```

`evals/cases` altında beklenen sonuçlarıyla sekiz sentetik belge var. `score.py`, skill'in ürettiği `findings.json` dosyasını bunlarla karşılaştırır.

### Sürüm çıkarma

Eklenti, `.claude-plugin/marketplace.json` içindeki ZIP'i kurar; yani `main`'e birleştirmek eklenti kullanıcılarına ulaşmaz. Yeni sürüm için:

1. Release'i `source-check.zip` dosyasıyla yayınla.
2. Yeni bir PR'da `marketplace.json`'a yeni ZIP'in adresini ve SHA-256 değerini yaz. Yayınlanmış bir sürümün ZIP'ini değiştirme, kurulumlar hata verir.

## Katkı

Hata bildirimi ve pull request'ler açık. Büyük değişiklikler için önce bir issue aç.

- **Issue'ya ya da pull request'e asla gerçek bir belge veya gerçek notlarını ekleme.** Sorunu küçük, uydurma bir örnekle göster.
- Gerçek veri içeren test vakaları git'in yok saydığı `evals/private/` klasörüne girer. `evals/cases/` altına yalnızca sentetik vakalar konur.
- Pull request açmadan önce `py -m pytest` çalıştır.

Güvenlik sorununu gizli bildirmek için [SECURITY.md](SECURITY.md) dosyasına bak.

## Lisans

[MIT](LICENSE)
