---
icon: lucide/youtube
---

# YouTube indirmelerini iyileştir

YouTube ve YouTube Music yaklaşık **128–160 kbps** ses verir. Downtify bunu seçtiğin biçimde, örneğin MP3 320 olarak kaydeder, ama etiket kaynağın sahip olmadığını geri getiremez: dosya 320 kbps der, ses yine 128 civarındadır. Gerçek 320 kbps kopyalar Soulseek’ten (slskd) gelir.

**YouTube indirmelerini iyileştir** bu şarkıları bulur ve her birini **otomatik olarak** Soulseek’ten gerçek bir kopyayla değiştirir: incelenecek bir şey yoktur. Değiştirilen her dosya [müzik çöp kutusuna](music-trash.md) gider, yani geri alabilirsin. Soulseek’te yeterince iyi ya da güvenilir bir kopya yoksa şarkı yalnızca YouTube kopyası olarak kalır ve sayfa nedenini söyler.

Yalnızca yöneticiler kullanabilir (bkz. [Kullanıcılar ve oturum açma](users.md#admins-and-users)). [slskd](slskd-navidrome.md) ve [müzik çöp kutusu](music-trash.md) gerekir.

## Açmak

**Bakım → YouTube indirmelerini iyileştir** üzerinden aç.

Bölümü açmak hiçbir şey okumaz ve yazmaz. Sen **Başlat**’a basana (ya da **Her gece devam et**’i açana) kadar hiçbir şey değiştirilmez.

## Neleri bulur

- **Downtify’ın YouTube’dan veya YouTube Music’ten indirdiği şarkılar.** Downtify her indirmenin nereden geldiğini hatırlar.
- **Kaynağı bilinmeyen eski kayıplı şarkılar** (Downtify bunu kaydetmeye başlamadan önce indirilenler). Her biri **bir kez** kontrol edilir: yüksek frekanslarının nerede bittiğine ve nasıl yapıldığına bakılır. Bir YouTube dönüşümü ya da 16 kHz civarında bir kesim, etiket ne derse desin düşük kaliteli bir kaynağı ele verir. Bunun için sunucuda FFmpeg gerekir; o olmadan yalnızca YouTube kaynağı bilinen şarkılar iyileştirilir.

Soulseek’ten, Deemix’ten ya da bir müzik klasöründen gelen şarkılara dokunulmaz, kayıpsız (FLAC) dosyalara da. Sesi zaten iyi olan bir şarkı **Zaten iyi** altında görünür ve yeniden kontrol edilmez.

## Bir şarkı nasıl iyileştirilir

Downtify her şarkı için Soulseek’te [Düşük bit hızı raporu](low-bitrate-report.md) ile aynı şekilde arar ve yalnızca **şarkının gerçek kalitesinden daha iyi** bir kopyayı alır (YouTube şarkılarında yaklaşık 128 kbps): önce 320 kbps MP3, sonra 256 kbps ve üstü, sonra 256 kbps ve üstü diğer kayıplı biçimler. Kayıpsız kopyalar kullanılmaz; **Kaçınılacak biçimler** ([İndirme ayarları](download-settings.md)) içindeki bir biçim ise asla.

Eşleşme net olduğunda Downtify kopyayı indirir ve kontrol eder: okunabilir ses, doğru şarkı, aşağı yukarı aynı süre, şarkından gerçekten daha iyi ve **kendi sesi onun da düşük kaliteli olduğunu ele vermemeli**. Geçen bir kopya şarkıyı tam olarak Düşük bit hızı raporundaki **Değiştir** gibi değiştirir: aynı etiketler, kapak ve şarkı sözleri, her çalma listesi, beğeni ve puan ona taşınır, eski dosya da **Başlat**’a basan yöneticinin müzik çöp kutusuna gider.

Sesi ne bir yönde ne de diğer yönde değerlendirilemeyen bir kopya da alınır: diğer tüm kontrollerden zaten geçmiştir. Yalnızca belirsiz eşleşmeler varsa (örneğin sanatçı içermeyen ve başka bir sürüm olabilecek bir dosya adı), hiçbir şey indirilmez ve şarkı **Yalnızca zayıf eşleşmeler** altında YouTube kopyası olarak kalır.

Downtify slskd’yi yormaz: her seferinde bir şarkı, iki şarkı arasında yarım dakika ve kendi indirmelerin sürerken ya da [indirme kuyruğunda](download-queue.md) beklerken hiç iyileştirme yok. Duraklatılmış bir indirme kuyruğu, boş olsa bile onu bekletir: sayfa o zaman **Bekliyor: indirme kuyruğun duraklatıldı** der ve kuyruğa giden bir düğme gösterir. [Bakım için yuvalar](download-settings.md#slots-for-maintenance) açıkken o kadar şarkı üzerinde kendi yuvalarında aynı anda çalışır ve indirmelerini beklemeyi bırakır (duraklatılmış bir kuyruk onu yine durdurur).

[Odak modunda](maintenance.md#focus-mode) kendi indirmelerin bekler ve yükseltme tüm indirme yuvalarını alır. Önce üzerinde çalıştığı şarkıyı bitirir. Aynı anda asla slskd'nin kabul ettiğinden fazla şarkı üzerinde çalışmaz: her yuva türü için 8 ([Eşzamanlı indirmeler](download-settings.md#parallel-downloads) ve [Bakım için yuvalar](download-settings.md#slots-for-maintenance)), yani en fazla 16.

## Çalıştırmak

- **Başlat** arka planda bir çalışma başlatır. Sayfadan ayrılabilirsin; çalışma sürer ve yeniden başlatmadan sonra kendiliğinden devam eder.
- **Durdur** hemen durur: hâlâ inen şarkı iptal edilir ve bir sonraki çalışmayı bekler (zaten inmiş bir kopya yine de yerine konur).
- **Her gece devam et** her gece 3:00’te (sunucu saati) kalan şarkılardan en fazla 200 tanesini işler. Varsayılan olarak kapalıdır.

Bir çalışma sürerken sayfa üzerinde çalışılan şarkıyı (ya da **İndirmelerinin bitmesi bekleniyor** bilgisini) ve ilk seferde kaynağı bilinmeyen kaç şarkının kontrol edildiğini gösterir. Sayaçlar kaç şarkının **Bulunan** olduğunu ve kaçının **Bekleyen**, **İyileştirilen** ve **YouTube kopyası olarak kalanlar** olduğunu gösterir.

**Kuyruk** sayfası da çalışmayı gösterir: **YouTube indirmeleri iyileştiriliyor**, kaç şarkı kaldığı, üzerinde çalışılan şarkı ve bu sayfaya bir bağlantı. Çalışmıyor ama **Her gece devam et** açıksa, sade bir satır her gece 3:00’te çalıştığını söyler.

slskd yanıt vermezse ya da Soulseek ağından düşerse çalışma durur ve bunu söyler; üzerinde çalışılan şarkı bir dahaki sefere yeniden denenir. [Yalnızca kitaplık modunda](library-only.md) hiçbir şey çalışmaz.

## YouTube kopyası olarak kalan şarkılar

**YouTube kopyası olarak kalanlar**, Soulseek’te iyi ya da güvenilir bir kopyası olmayan şarkıları nedene göre gruplar. Bu şarkılar tam olarak oldukları gibi kalır. Her neden neyin yardımcı olabileceğini söyler ve **Şarkıları göster** onları listeler (her nedenin ilk 1.000 şarkısı). Kopya bulunamadı ya da kabul edilmedi anlamına gelen nedenlerde her şarkının satırı ne zaman ve hangi ayarlarla denendiğini söyler; **Şimdikinden farklı ayarlar** ise o günden beri değişmiş ayarlarla denenen şarkıları işaretler. Bu şarkılar asla kendiliğinden yeniden denenmez; ne bir sonraki çalışmada, ne gece, ne de ayarlar değiştiğinde: yeniden aramak istediğinde bir grupta **Yeniden dene**’e ya da **Tümünü yeniden dene**’e bas ya da bir [yeniden denetim](#rechecking) başlat.

| Neden                             | Ne yardımcı olabilir                                                                                                                                                           |
| --------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| **Kimse paylaşmıyordu**           | Daha sonra yeniden dene; **Normal arama** için daha uzun bir zaman sınırı aramalara daha çok zaman verir                                                                                   |
| **Hiçbir kopya eşleşmedi**        | Şarkının etiketlerini kontrol et; hiçbir ayar bunu değiştirmez; başka sürümler (mix, edit, live, remix…) bilerek atlanır, böylece yanlış bir sürüm asla şarkının yerine geçmez |
| **Yalnızca zayıf eşleşmeler**     | Daha sonra yeniden dene: daha iyi adlandırılmış bir kopya çıkabilir                                                                                                            |
| **Eşleşme yeterince yakın değil** | Daha sonra yeniden dene; hiçbir ayar bunu değiştirmez                                                                                                                          |
| **Yeterince iyi kopya yok**       | Daha az **Kaçınılacak biçim**                                                                                                                                                  |
| **Seninkinden iyi kopya yok**     | Hiçbir şey: **Tümünü yeniden dene** bunu atlar                                                                                                                                 |
| **Arama çalışmadı**               | Yeniden dene; **Normal arama** için daha uzun bir zaman sınırı                                                                                                                             |
| **Başlık veya sanatçı yok**       | Dosyaya ekle; **Tümünü yeniden dene** bunu atlar                                                                                                                               |
| **İndirme bitmedi**               | Daha sonra yeniden dene; **Normal arama** için daha uzun bir zaman sınırı veya **Kuyruk zaman aşımı**                                                                                      |
| **Kopya da düşük kaliteliydi**    | Yeniden dene: başka bir kopya gerçek olabilir                                                                                                                                  |

**Normal arama** zaman sınırı ve **Kuyruk zaman aşımı**, **Ayarlar → İndirmeler ve dosyalar → slskd kalitesi** altındadır; **Kaçınılacak biçimler** ise **Ayarlar → İndirmeler ve dosyalar** altında. Diğer nedenlerde (kopyada yanlış şarkı ya da süre, müzik çöp kutusunun şarkıyı reddetmesi, yazılamayan bir dosya) ne yapılacağını sayfa söyler.

## Yeniden denetleme

Soulseek’te yeterince iyi bir kopya yoksa Downtify **ne zaman** baktığını ve **hangi ayarlarla** karar verdiğini hatırlar: izin verilen biçimler (MP3, M4A, OGG ve Opus, **Kaçınılacak biçimler** hariç), süre toleransları ve bu görevin sabit 256 kbps alt sınırı. **Şarkıları göster** bunu her şarkının satırında gösterir. Downtify ayarları kaydetmeye başlamadan önce denenen şarkılarda yalnızca tarih görünür.

**slskd kopyası olmayan şarkıları yeniden denetle**, bu şarkıları şu anki ayarlarınla Soulseek’te yeniden arar. Kopya bulunamadı ya da kabul edilmedi anlamına gelen nedenleri kapsar: **Kimse paylaşmıyordu**, **Hiçbir kopya eşleşmedi**, **Yalnızca zayıf eşleşmeler**, **Eşleşme yeterince yakın değil**, **Yeterince iyi kopya yok**, **Seninkinden iyi kopya yok**, **Kopya da düşük kaliteliydi**, **Kopyada yanlış şarkı**, **Farklı süre** ve **Okunamayan ses**. Başarısız aramalar ve indirmeler, eksik etiketler ve yazma hataları **Yeniden dene** ile kalır.

- **Hepsi**, **Bir tarihten önce denenenler** (o günün başlangıcı, bulunduğun yere göre) ya da **Şimdikinden farklı ayarlarla denenenler** seçeneğini seç. Düğme kaç şarkı olduğunu söyler, örneğin **12 şarkıyı yeniden denetle**. Downtify ayarları kaydetmeye başlamadan önce denenen şarkılar üçüncü seçime girmez; sayfa kaç tane olduklarını söyler.
- Düğmeye basmadıkça hiçbir şey yeniden denetlenmez: ayar değişikliğinden sonra, gece ya da güncellemeden sonra da değil.
- Yeniden denetim, [Bakım](maintenance.md) kuyruğunda bir görevdir: diğerleri gibi sırasını bekler ve aynı anda yalnızca biri bekler (yeni bir seçim bekleyenin yerini alır). **Başlat** gibi slskd’ye ve müzik çöp kutusuna ihtiyaç duyar. **Durdur** normal bir çalışmadaki gibi çalışır.
- Yalnızca düğmeye bastığın anda seçiminin seçtiği şarkıları dener. Bekleyen şarkıları asla almaz ve yeni şarkı aramaz. Yeniden başlatmadan sonra kalan şarkılarla devam eder; **Durdur** sonrasında kalanlar, yeniden denetleyene kadar oldukları gibi durur.
- Daha iyi bir kopya, normal bir çalışmadaki gibi şarkının yerine geçer: eski dosya [müzik çöp kutusu](music-trash.md)na gider. Burada sayılanlar: **Kaçınılacak biçimler** ve süre toleransları. Bu görev, slskd en düşük bit hızın ne olursa olsun her zaman en az 256 kbps ister.

## Bir iyileştirmeyi geri almak

**Son iyileştirilenler** en son değiştirilen şarkıları listeler. **Çöp kutusunu** aç (**Çöp kutusunu aç**) ve eski dosyayı geri yükle; yeni kopyanın yanına geri gelir. İstemiyorsan yeni kopyayı Kitaplık’tan sil.

## API

| Yöntem | Yol                                    | Açıklama                                                                               |
| ------ | -------------------------------------- | -------------------------------------------------------------------------------------- |
| `GET`  | `/api/library/youtube-upgrade`         | Sayaçlar, nedenler, bir çalışmanın sürüp sürmediği, gece anahtarı                      |
| `GET`  | `/api/library/youtube-upgrade/files`   | Bir durumdaki şarkılar (`?status=failed`, `upgraded`, … ve `&reason=`)                 |
| `POST` | `/api/library/youtube-upgrade/start`   | Bir çalışma başlat (slskd veya müzik çöp kutusu kapalıysa `409`)                       |
| `POST` | `/api/library/youtube-upgrade/stop`    | Hemen dur (inen şarkı bekler)                                                          |
| `POST` | `/api/library/youtube-upgrade/retry`   | Başarısız şarkıları yeniden dene (bazı nedenler için `{"reasons": [...]}`)             |
| `GET`  | `/api/library/youtube-upgrade/recheck` | Bir yeniden denetimin kaç şarkıyı deneyeceği (`?which=all`, `before` veya `different`) |
| `POST` | `/api/library/youtube-upgrade/recheck` | Yeniden denetim başlat (`{"which": "all"}`; hiçbir şarkı uymuyorsa `409`)              |
| `PUT`  | `/api/library/youtube-upgrade/nightly` | **Her gece devam et**’i aç veya kapat (`{"on": true}`)                                 |
