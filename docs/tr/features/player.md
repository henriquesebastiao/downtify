---
icon: lucide/headphones
---

# Yerleşik oynatıcı

Downtify, indirdiğiniz müziği ayrı bir uygulama olmadan dinleyebilmeniz için bir web oynatıcıyla gelir. Kitaplıktaki herhangi bir parça, albüm, sanatçı veya çalma listesinde — ya da Kuyruktaki tamamlanmış bir indirmede — oynat’a basın, oynatıcı başlar.

## Oynatıcı çubuğu

Bir parça yüklüyken her sayfanın altında bir oynatıcı çubuğu süzülür: kapak, başlık ve sanatçı, karıştır, önceki, oynat/duraklat, sonraki, tekrarla, geçen/toplam süre ve sözler ile sıradakiler panellerine kısayollar (sözler paneli [gizlenebilir](#hiding-the-lyrics)). Geniş ekranlarda ayrıca bir ses kaydırıcısı ve üst kenarı boyunca bir arama çubuğu vardır; telefonda temel öğelere indirgenir ve ince bir ilerleme çizgisi gösterir.

Başlığın yanında [şarkıyı beğenmek](liked-songs.md) için bir kalp vardır; telefon, başlığa yer kalsın diye onu çubuktan çıkarır, onun yerine **Şimdi çalıyor** içinde ve parça listelerinde tutar.

**Şimdi çalıyor**’u açmak için başlığa veya kapağa ya da genişlet düğmesine tıklayın.

## Şimdi çalıyor

Geçerli albüm kapağından alınan renklerle tonlanmış tam ekran bir görünüm:

- **Büyük kapak**, başlık ve sanatçı (o sanatçıya, albüme veya çalma listesine gitmek için sanatçıya ya da *Çalındığı yer* etiketine tıklayın), başlığın yanında [şarkıyı beğenmek](liked-songs.md) için bir kalp. Kapak ve sözler pencereyle birlikte küçülür — yalnızca yüksekliğini değiştirdiğinizde bile — böylece başlığın altında kalırlar.
- **Arama çubuğu** — tıklayın veya sürükleyin, odaktayken ok tuşlarını kullanın. Bir parça çalarken, albüm kapağından alınan renklerde yumuşak dalgalar çalınan kısmın üzerinde süzülür; duraklatıldığında düzleşir ve sisteminiz azaltılmış hareket istiyorsa sabit kalır
- **Oynatma denetimleri** — karıştır, önceki, oynat/duraklat, sonraki, tekrarla (kapalı → tümünü tekrarla → birini tekrarla)
- **Ses** ve sessize alma düğmesi; oturumlar arasında kaydedilir. Seviyeyi donanım düğmelerinin denetlediği telefonda gizlidir
- **Uyku zamanlayıcısı** — oynatmayı 15, 30, 45, 60 veya 90 dakika sonra ya da geçerli parçanın sonunda durdurur. Kalan süre zamanlayıcı düğmesinin yanında görünür
- **Dosya bilgisi** — çalan dosyanın biçimi ve boyutu

Dört panel geniş ekranlarda kapağın yanında yer alır, telefonda onun yerini alır:

- **Şarkı sözleri** — zamanlamalı sözler geçerli satırı vurgular ve şarkıyla kayar; oraya atlamak için bir satıra tıklayın. Düz sözler olduğu gibi gösterilir. Sözler, parçanın yanındaki `.lrc` dosyasından ya da etiketlerine gömülü olanlardan gelir — bkz. [Şarkı sözleri](lyrics.md). Bu paneli gizleyebilirsiniz — bkz. [Sözleri gizleme](#hiding-the-lyrics).
- **Sıradaki** — oynatma kuyruğu. Parçaları yeniden sıralamak için sürükleyin, tek tek parçaları kaldırın ya da geçerli parçadan sonraki her şeyi temizleyin.
- **Ayrıntılar** — başlık, sanatçı, albüm, parça numarası, yıl, uzunluk, biçim, boyut, eklenme tarihi ve dosya yolu.
- **Ekolayzır** — sesi on frekans bandıyla şekillendirin; bkz. [Ekolayzır](#equalizer).

Şimdi çalıyor, sayfa adresinin bir parçasıdır (`?np=1`, ayrıca `&panel=lyrics|queue|details|equalizer`); böylece tarayıcının Geri düğmesi onu kapatır ve yeniden yükleme açık tutar.

## Sözleri gizleme

Kapağı ve kuyruğu sözler olmadan mı tercih edersiniz? **Ayarlar → Genel → Oynatıcı → Oynatıcıda şarkı sözlerini göster**’i kapatın. Hemen uygulanır ve oynatıcıda sözlere götüren her şeyi kaldırır:

- **Şarkı sözleri** paneli ve sekmesi (telefonda, Şimdi çalıyor alt kısmındaki düğmesi);
- oynatıcı çubuğundaki söz düğmesi;
- kısayol listesinden (`?`) de kaldırılan `L` kısayolu.

Şimdi çalıyor bunun yerine **Sıradaki**’nde açılır. Kapatmadan önceki bir `&panel=lyrics` bağlantısı da boş bir sekme yerine oraya düşer. Sözler gizliyken oynatıcı bir parçanın sözlerini hiç istemez.

::: info Gizlemek silmek değildir
Bu yalnızca oynatıcının gösterdiğini değiştirir. Dosyalarınız Downtify’ın içlerine gömdüğü sözleri korur ve yanlarındaki `.lrc` dosyaları yerinde kalır; böylece medya sunucuları ve diğer oynatıcılar onları yine görür. İndirmeler de söz getirmeye devam eder — bu, **Etiketler ve sözler** altındaki ayrı **Şarkı sözlerini indir** ayarıdır (bkz. [Şarkı sözleri](lyrics.md)).
:::

Tema ve ekolayzır gibi bu seçim de tarayıcıda (`localStorage`) saklanır; yani cihaz ve tarayıcı başınadır, Downtify sunucusu başına değil — sözleri telefonda gizleyip bilgisayarda açık tutabilirsiniz.

## Ekolayzır

Şimdi çalıyor’un **Ekolayzır** panelinde (veya `E`’ye basın) on bantlı grafik bir ekolayzır. **Deneysel** olarak işaretlidir: hâlâ değişebilir ve bazı tarayıcılarda sorun çıkarabilir (bkz. [Tarayıcı desteği](#browser-support)).

- 31, 62, 125, 250, 500 Hz ve 1, 2, 4, 8, 16 kHz’de **bantlar**, her biri 0,5 dB adımlarla ±12 dB. 31 Hz ve 16 kHz bantları shelf’tir; yani altındaki / üstündeki her şeyi de yükseltir veya keser. Bir bandı sürükleyin ya da odaklanıp ok tuşlarını kullanın (1 dB için `Page Up`/`Page Down`, sınırlar için `Home`/`End`); çift tıklama onu 0’a sıfırlar.
- **Hazır ayarlar** — Düz, Bas güçlendirme, Tiz güçlendirme, Vokal, Rock, Elektronik ve Akustik. Sonra herhangi bir bandı oynatmak hazır ayarı **Özel**’e çevirir.
- **Ön amfi** — her şeyin üstüne ±12 dB.
- **Açma/kapama anahtarı** ve **Sıfırla** (Düz’e, ön amfi 0’a, kapalıya döner). Bir bandı oynatmak veya bir hazır ayar seçmek ekolayzırı da açar.
- Kaydırıcıların arkasındaki eğri, tüm bantların birleşik yanıtıdır.

Bantları yükseltmek yüksek sesli müziği tam ölçeğin ötesine iter ve bozar; bu yüzden Downtify sesi eğrinin en yüksek güçlendirmesi kadar otomatik olarak düşürür — panel ne kadar olduğunu söyler. Bu tepeyi 0 dB’de tutar, böylece güçlendirilmiş bir hazır ayar sesi yalnızca yükseltmek yerine yeniden şekillendirir. Ön amfiyi 0 dB’nin üzerine çıkarmak bu güvenlik payını kaldırır ve panel yüksek bölümlerin bozulabileceği uyarısını verir.

Ayarlar tarayıcıda (`localStorage`) saklanır ve siz değiştirene kadar çaldığınız her şeye, her sekmede uygulanır. Tarayıcı başınadır, Downtify sunucusu başına değil.

### Tarayıcı desteği

Ekolayzır, tüm güncel tarayıcılarda bulunan Web Audio API’yi kullanır. Siz açana kadar oynatma Web Audio’ya hiç dokunmaz. Açıldıktan sonra ziyaretin geri kalanındaki ses ondan geçer — kapatmak yalnızca tüm bantları düzleştirir.

::: warning iPhone ve iPad’de Safari
iOS, ekran kilitlendiğinde ya da uygulama değiştirdiğinizde Web Audio’yu duraklatabilir; bu, ekolayzır açıkken oynatmayı durdurur. Ekran kapalıyken dinliyorsanız ekolayzırı kapatın ve sayfayı yeniden yükleyin.
:::

## Kuyruğu oluşturma

Bir albüm, sanatçı, çalma listesi veya parça listesini çalmak, o parçaları seçtiğinizden başlayarak sırayla kuyruğa alır. Bir koleksiyonda **Karıştır** onu rastgele sırayla başlatır. İndirmediğiniz parçalar doğrudan kuyrukta tam olarak çalar ve sunucunun akış önbelleğinden sunulur: biri çalarken sonraki zaten bir parça önceden hazırlanır; böylece oynatma indirilmemiş satırların arasından durmadan geçer — tarayıcının kendisinin YouTube’a ulaşamadığı yerlerde bile. Akıtılan bir parça asla kaydedilmez, beğenilmez veya yeniden yüklemeler arasında hatırlanmaz.

Her parçanın menüsünde (**⋯** düğmesi veya masaüstünde sağ tık) şunlar vardır:

- **Sıradaki olarak çal** — geçerli parçanın hemen ardına ekle
- **Kuyruğa ekle** — sona ekle
- **Albüme git** / **Sanatçıya git**
- **Bu cihaza kaydet** — dosyayı tarayıcı üzerinden indir
- **Kitaplıktan sil**

Aynı eylemler Kitaplıktaki çok parçalı bir seçim için de geçerlidir.

Kuyruk, geçerli parça, konumu, karıştır ve tekrarla hatırlanır; böylece Downtify’ı yeniden açmak kaldığınız yerden sürdürür (2000’den fazla parçalık kuyruklar hatırlanmaz). Silinen dosyalar kuyruktan otomatik olarak düşer.

## Başka bir cihazda devam etme

Aynı hesap başka bir yerde — başka bir tarayıcıda, başka bir sekmede ya da bunu destekleyen bir uygulamada — müzik çalarken üst çubuğun sağında **Cihazlar** düğmesi (iki ekran) belirir. Her diğer cihazı adı, çaldığı şarkı ve çalıyor mu duraklatılmış mı bilgisiyle listeleyen bir panel açar. Yalnızca en az bir başka cihaz olduğu sürece görünür.

Her cihaz için şunları yapabilirsiniz:

- onu buradan yönetmek için **Önceki şarkı**, **Oynat** / **Duraklat** ve **Sonraki şarkı** düğmelerini kullanmak;
- **Burada devam et**: sırası buraya, kaldığı şarkıda ve anda yüklenir; diğer cihaz duraklar ve müziğin nereye geçtiğini söyler;
- **Orada dinle**: bu sekmenin sırasını ve konumunu o cihaza göndermek; cihaz çalmaya başlarken bu sekme duraklar. Yalnızca bu sekmede kitaplığınızdan bir şarkı yüklüyken görünür ve ulaşılamayan bir cihaz hata gösterir.

Liste cihazları canlı izler. Duraklatılmış bir cihaz listede kalır ve duraklatıldıktan sonra 30 dakikaya kadar yine yönetilebilir.

Yalnızca kendi cihazlarınız listelenir, başka bir hesabınkiler asla. Bir cihaz, çalmayı bıraktıktan ya da kapatıldıktan yaklaşık 90 saniye sonra listeden düşer. Kitaplığınızdaki şarkılar aktarılır: indirilmemiş akış şarkıları, önizlemeler ve podcast'ler aktarılmaz. Uygulamalar bunu desteklediklerinde katılır (bkz. [mobil istemci sözleşmesi](../mobile-client-contract.md#continue-on-another-device)).

### Eşzamanlı çal

Birkaç cihazınız aynı şarkıyı aynı anda çalabilir; ister aynı odada ister farklı odalarda. **Cihazlar** panelinde **Eşzamanlı çal**, katılacak cihazları işaretlemenizi (**Bu cihaz** dahil; en az iki) ve ardından **Eşzamanlamayı başlat** düğmesine basmanızı sağlar. Çalan cihaz lider olur (önce bu sekme); diğerleri onu izler, şarkısını yükler ve ondan birkaç milisaniye içinde kalır. Liderde duraklatmak, ileri sarmak ya da şarkı değiştirmek herkesi hareket ettirir. Panel, grubun şarkısını tüm grup için tek sıra **Önceki şarkı**, **Oynat** / **Duraklat**, **Sonraki şarkı** düğmesiyle gösterir; altında cihaz başına bir satır vardır: yalnızca orada çalmak için bir cihaza dokunun (**Burada çal** / **Orada çal**); satırın hoparlör düğmesi onu çıkışlara ekler veya çıkarır (sesi çalan son cihaz kapatılamaz); **Tümünü çal** hepsini çaldırır. Bir izleyicide basılan **Önceki şarkı**, **Oynat** / **Duraklat** ve **Sonraki şarkı** liderine gönderilir.

- **Eşzamanlamadan ayrıl** bu cihazı çıkarır ve diğerlerini çalar bırakır; **Eşzamanlamayı durdur** grubu herkes için bitirir.
- **Eşzamanlama gecikmesi** (−500 ile +500 ms arası, bu cihazda saklanır) yalnızca bu cihazı kaydırır. Geç duyulan bir Bluetooth hoparlör için artırın, erken duyulan için azaltın; hoparlörler kulakla hizalanana kadar. Tarayıcılar ses çıkışı gecikmesini yalnızca kabaca bildirir, bu yüzden bu kaydırıcı kablosuz bir çıkışa ince ayar yapmak içindir.
- **Ses düzeyi** her cihazın kendisine aittir: Cihazlar panelindeki her satırda (bu cihaz, diğerleri ve kendi başına çalanlar) o cihazın ses düzeyini burada ya da uzaktan ayarlayan bir ses düzeyi çubuğu vardır; cihaz onu uygular ve geri bildirir. Bu hoparlör düğmesi değildir: hoparlör cihazı grubun sesine ekler ya da çıkarır, çubuk ise yalnızca ne kadar yüksek çaldığını değiştirir (0’a ayarlı bir cihaz yine de ses veriyor sayılır). Lider ses düzeyini diğerlerine dayatmaz, takipçi de kendisininkini iletmez; sessiz bir cihaz, sesi alacağı an için düzeyini korur; ses düzeyini bildirmeyen bir cihazda (eski bir uygulama) çubuk görünmez.
- Bir cihaz bir gruptayken kendi oynatma hızı ayarı bir kenara konur ve gruptan ayrılınca geri yüklenir; bir izleyici kendiliğinden sonraki şarkıya geçmez, lideri bekler.
- Lider giderse (sekmesi kapanır, durur, ağı kaybeder), gruptaki sonraki cihaz devralır ve müzik kesintisiz sürer; gösterişsiz bir mesaj hangi cihazın devraldığını söyler. Yalnızca sessizleşen bir lider yaklaşık 4 saniye sonra değiştirilir ve bu arada izleyiciler kendi başlarına çalmaya devam eder.

Doğruluk: birkaç saniye sonra cihazlar birbirinden yaklaşık 30 ms içinde oturur (hedef budur; her cihazın ses çıkışına ve 30 saniyede bir ölçülen ağ gidiş-dönüş süresine bağlıdır). Çok uzakta kalan bir cihaz doğru yere atlar, neredeyse doğru olan perdeyi değiştirmeden en fazla %5 hızlanır ya da yavaşlar. Sınırlar: yalnızca kitaplığınızdaki şarkılar eşzamanlı çalar (şarkıya sahip olmayan bir izleyici bunu söyler), yalnızca kendi cihazlarınız katılabilir, bir cihazın **Bu cihaz** olarak görünmesi için çalma bildirmiş olması (bir şarkı yüklü olması) gerekir ve kablosuz çıkışlar hiçbir tarayıcının tam ölçemediği bir gecikme ekler.

## Klavye ve medya tuşları

| Tuş | Eylem |
|-----|--------|
| `Space` | Oynat / duraklat |
| `←` / `→` | 5 saniye ileri/geri sar |
| `Shift` + `←` / `→` | Önceki / sonraki parça |
| `↑` / `↓` | Ses |
| `M` | Sessiz |
| `S` | Karıştır |
| `R` | Tekrarla |
| `L` | Sözleri aç ([gizlenmedikçe](#hiding-the-lyrics)) |
| `Q` | Sıradakini aç |
| `E` | Ekolayzırı aç |
| `Ctrl` / `⌘` + `K` veya `/` | Ara |
| `Ctrl` / `⌘` + `F` | Listede ara (bir listenin sayfasında) |
| `G` sonra `L` / `D` | Kitaplığa / kuyruğa git |
| `Esc` | Şimdi çalıyor’u kapat |
| `?` | Tüm kısayolları göster |

Kısayollar bir alana yazarken ya da bir iletişim kutusu açıkken yok sayılır.

Oynatıcı geçerli parçayı işletim sistemine de bildirir (Media Session); böylece kilit ekranı denetimleri, kulaklık düğmeleri ve klavye medya tuşları çalışır, sistem destekliyorsa kapak da gösterilir.

## Nasıl çalışır

Parçalar, her dosyanın etiketlerinden başlık, sanatçı, albüm, parça numarası, yıl ve uzunluğu okuyan kitaplık listesinden (`GET /tracks`) gelir. Dosyalar `/downloads` statik bağlama noktasından sunulur; [yerinde bırakılan](slskd-navidrome.md#leave-files-in-place) slskd indirmeleri `/media/slskd/…` üzerinden çalınır. Kapak `/cover`’dan, sözler `/lyrics`’ten gelir — bkz. [API başvurusu](../api-reference.md#file-management).

Oynatma tarayıcının yerel HTML5 sesini kullanır. Eklenti yok, ek işlem yok.

## Desteklenen biçimler

Oynatıcı, tarayıcınızın HTML5 ses motorunun desteklediği her biçimi çalabilir. Bu genellikle tüm modern tarayıcılarda MP3, M4A/AAC, OGG ve OPUS’u kapsar. FLAC desteği değişir — Chrome ve Edge yerel olarak destekler; Firefox ve Safari desteklemeyebilir.
