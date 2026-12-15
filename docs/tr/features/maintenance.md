---
icon: lucide/activity
---

# Bakım

Bazı işler kütüphanendeki her şarkıya dokunur: eksik şarkı sözlerini aramak, bozuk dosyaları aramak, ses seviyesini ölçmek. Büyük bir kütüphanede çok bellek kullanabilirler, küçük bir sunucuda ise birkaçı aynı anda belleğin tamamını doldurabilir. **Bakım** sayfası bu işleri tek yerde toplar ve **sırayla çalışmalarını** sağlar, böylece Downtify verdiğin bellekte kalır.

Sayfayı yalnızca yöneticiler görür (bkz. [Kullanıcılar ve Giriş](users.md#admins-and-users)). Kenar çubuğunda **Kuyruk**'tan hemen sonra yer alır. İşler çalışırken veya beklerken bu girişte bir sayı görünür.

## Sayfa neyi gösterir

- **Bellek**: Downtify'ın şu an ne kadar bellek kullandığı, altında kalmaya çalıştığı **bütçe** ve varsa kapsayıcının sınırı. Bellek dolmaya başlayınca bir uyarı çıkar.
- **Önerilen kapsayıcı sınırı**: kapsayıcıya ne kadar bellek verilmesi gerektiği. **Neden?** bu sayının her bir parçasının ne için olduğunu gösterir.
- **Şimdi çalışanlar**: çalışan her büyük iş, ilerlemesiyle ve yeterli veri olunca yaklaşık kalan süresiyle. **Ayrıntılar** işin kendi ekranını açar; orada duraklatabilir veya durdurabilirsin.
- **Sırada bekleyenler**: başlamaya hazır ama sırasını bekleyen işler, sırayla. **Kaldır** birini sıradan çıkarır.
- **Yeniden başlatmayla durdurulanlar**: Downtify yeniden başlatıldığında çalışan veya bekleyen işler. Sayfanın işi kendisinin başlatabildiği yerde **Yeniden başlat** onu baştan başlatır. Aksi halde **Aç** seni işin ekranına götürür.
- **Bir iş başlat**: seçim gerektirmeyen işler (Doktor'un sağlık kontrolü, bozuk şarkıları bulma, dönüştürülecek biçimleri bulma ve ses seviyesi taraması). Seçim gerektiren işler, örneğin [kütüphane yükseltme](library-upgrade.md) ve [düşük bit hızı raporu](low-bitrate-report.md), bunun yerine kendi ekranını açar.
- **Deezer’dan puanlar**: Navidrome’daki şarkılarına Deezer’daki popülerliğine göre yıldız verir; seçenekleri ve **Şimdi çalıştır** düğmesi buradadır. Eskiden **Ayarlar → Navidrome** altındaydı; bkz. [Deezer’dan puanlar](navidrome-ratings.md).
- **Son işler**: biten, durdurulan veya başarısız olan son işler.

Sayfa birkaç saniyede bir kendiliğinden yenilenir; bu yüzden yeniden yükledikten sonra veya başka bir cihazda doğrudur. Bu işlerin ekranları olduğu yerde kalır; artık bir iş sırasını beklerken bunu da söylerler.

## Hangi işler sırada bekler

Bu işler, nereden başlatırsan başlat sıradan geçer:

- [kütüphane yükseltme](library-upgrade.md), taraması ve çalıştırması (sözler, kapaklar, etiketler vb.);
- [Doktor](doctor.md)'dan sağlık kontrolü, bozuk şarkıları bulma, dönüştürülecek biçimleri bulma ve MP3'e dönüştürme;
- [düşük bit hızı](low-bitrate-report.md) araması;
- ses seviyesi taraması ([Ses seviyesi normalleştirme](playback-normalization.md));
- çalma listesi ve albüm kapağı kontrolü.

Diğeri meşgulken birini başlatırsan ekran sıradaki yerini söyler ve iş sırası gelince kendiliğinden başlar. Hiçbir şey kaybolmaz: sıra kaydedilir ve yeniden başlatmadan sonra bekleyen işler **Yeniden başlatmayla durdurulanlar** altında görünür. Doktor aynı anda tek bir kontrol çalıştırır: bir Doktor kontrolü çalışırken başka birini başlatmak sıraya girmek yerine «Doktor meşgul» mesajıyla reddedilir; mevcut kontrol bitince yeniden başlat.

Şunlar **beklemez** ve asla tutulmaz:

- **İndirmeler ve izleme kontrolleri.** Bellek bekleyen bir iş bir indirmeyi asla yavaşlatmaz veya durdurmaz.
- **Yedeklemeler, yıldız puanları ve Wanted kontrolü.** Bellekten çok ağı kullanırlar ve bir yedekleme uzun bir taramanın arkasında beklememelidir. Yıldız puanları ve Wanted kontrolü çalıştıkları sürece **Şimdi çalışanlar** altında görünür.
- **İndirme kuyruğunu duraklatan Doktor işleri** (slskd taraması ve temizlik). Kısadırlar ve tutmak indirmelerini duraklatılmış bırakırdı.

## Bellek bütçesi

**Bütçe**, Downtify'ın altında kalmaya çalıştığı bellektir. Sayfada **Bellek** altında şunlardan birini seç:

- **Otomatik** (varsayılan): kapsayıcının bellek sınırının %85'i. Kapsayıcı sınırı yoksa makinenin belleğinin yarısı; sayfa bu durumda sınır bulunamadığını söyler ve bir sınır koymanı önerir.
- **Elle ayarla**: GB cinsinden bir sayı, 0,1 ile 1024 arasında. Otomatik sayı kurulumuna uymuyorsa kullan. 0 sayısı otomatik demektir.

«Kullanılan» olarak gösterilen sayı, kapsayıcının gerçekten ihtiyaç duyduğu bellektir; belleğin bitmesi bakımından önemli olan odur. Sistemin yalnızca müzik dosyalarını okuyarak doldurduğu ve bellek gerektiğinde boşaltılan önbelleği içermez. Bir NAS'ınki gibi önbelleği sayan bir pano daha büyük bir sayı gösterebilir.

Downtify belleğe birkaç saniyede bir bakar ve üç seviyeden birine ayırır:

| Seviye   | Kullanılan bellek      | Ne olur                                                                                 |
| -------- | ---------------------- | --------------------------------------------------------------------------------------- |
| Normal   | Bütçenin %70'inin altı | Kullanım bütçenin %40'ının altındayken iki büyük iş aynı anda çalışabilir; üstünde bir. |
| Dikkatli | %70 ile %85 arası      | Aynı anda bir büyük iş.                                                                 |
| Tutma    | %85'in üstü            | Hiçbir büyük iş başlamaz. Sırada beklerler.                                             |

Seviyeler arasında bir aralık vardır; böylece işler bir sınırın yakınında birkaç saniyede bir başlayıp durmaz. «Dikkatli»den yalnızca %65'in altında çıkılır. «Tutma»dan yalnızca %60'ın altında ve başladıktan en az 30 saniye sonra çıkılır.

İşler beklerken bir tutma ilk kez başladığında [bildirim](notifications.md) kanallarına bir **Bellek** mesajı gider. Tutma sürdükçe tekrarlanmaz.

Bu sayfadaki her iş, ne zaman başladığını, ne kadar ilerlediğini ve ne zaman bittiğini ya da başarısız olduğunu da bu kanallara bildirir: Doctor işleri, kütüphane iyileştirme, ses yüksekliği ölçümü, düşük bit hızı araması ve yıldız puanları (anları her görev için sen seçersin). İş sırasının kendine ait bir **Bakım** mesajı vardır: bir iş sırasını bekliyor, bekleyen bir iş başlayamadı ya da bir yeniden başlatma işleri durdurdu (açılıştan bir dakika sonra gönderilir, kendiliğinden devam edenler hariç).

::: info Henüz bir işin ortasında değil
Şimdilik bütçe, işlerin ne zaman **başlayacağına** karar verir. Zaten çalışan bir iş yarıda duraklatılmaz; her iş, küçük gruplar halinde çalışacak şekilde değiştirildiğinde bunu öğrenecek. O zamana kadar kapsayıcı sınırını biraz payla belirle (aşağıya bak).
:::

## Önerilen kapsayıcı sınırı

Sayfa dört parçayı toplar ve toplamı tam GB'a yukarı yuvarlar:

| Parça                 | Boyut                                                                              |
| --------------------- | ---------------------------------------------------------------------------------- |
| Downtify'ın kendisi   | Yaklaşık 340 MB                                                                    |
| Kütüphanen            | Her 1.000 şarkı için yaklaşık 12 MB                                                |
| Aynı anda indirmeler  | Her [paralel indirme](download-settings.md#parallel-downloads) için yaklaşık 60 MB |
| Bir büyük iş için pay | Yaklaşık 840 MB                                                                    |

Bakım indirmeleri için yuvalar (Ayarlar → İndirmeler) burada eşzamanlı indirme sayılır. Boyutlar, Downtify'ın 70.000 şarkılık bir kütüphanede ölçülmesinden gelir; indirme boyutu bir tahmindir, çünkü o testte indirme yapılmadı. Örneğin 70.000 şarkı ve 8 paralel indirme 340 + 840 + 480 + 840 = 2.500 MB eder, yani sayfa **3 GB** önerir. Bunu söz olarak değil, iyi bir başlangıç noktası olarak gör: gerçek kütüphanelerde etiketler daha uzun, kapaklar daha büyük ve kopyalar test kütüphanesinden daha fazladır.

## Kapsayıcıya bellek sınırı koymak

Sınır olmazsa Downtify sunucunun tüm belleğini kullanabilir ve üzerindeki diğer her şey zarar görür. Sınır varsa Downtify ne kadar yeri olduğunu görür ve işleri bunun içinde tutar.

### Docker Compose

`docker-compose.yml` dosyandaki ([Docker Compose](../getting-started/docker-compose.md)) `downtify` hizmetine `mem_limit` ekle, sonra uygulamak için `docker compose up -d` çalıştır:

```yaml
services:
  downtify:
    image: ghcr.io/henriquesebastiao/downtify:latest
    mem_limit: 3g
```

Düz `docker run` ile `--memory` ekle:

```bash
docker run -d --memory 3g -p 8000:8000 ghcr.io/henriquesebastiao/downtify:latest
```

### ZimaOS ve diğer NAS ekranları

Downtify uygulamasının menüsünü aç ve **Ayarlar**'ı seç (bazı sürümlerde **Düzenle** veya **Yapılandır**). Bellek sınırını bul; genellikle işlemci ayarının yanında bir kaydırıcı veya MB ya da GB cinsinden bir alandır. Önerilen boyuta ayarla ve kaydet. Uygulama yeni sınırla yeniden başlar. Adlar sürümler ve NAS markaları arasında farklıdır; kapsayıcıya bellek sınırı koyan her alan `mem_limit` ile aynı işi yapar.

Yeniden başlatmadan sonra Bakım sayfasını aç: sınırı bütçenin yanında göstermeli ve **Otomatik** altındaki bütçe bunun %85'i olmalı.

## Bilmekte fayda var

- Bir iş daha fazla bellek verdiğin için daha hızlı çalışmaz; bütçe yalnızca aynı anda kaç işin çalışacağına ve yeni bir işin ne zaman başlayabileceğine karar verir.
- Duraklatılmış bir kütüphane yükseltmesi, sen onu sürdürene veya durdurana kadar sırasını tutar; bu yüzden diğer büyük işler arkasında bekler.
- Sıra ve bellek sayıları indirmeleri, aramayı veya oynatıcıyı yavaşlatmaz.
- Sisteminde bellek hiç okunamıyorsa (örneğin Downtify Windows'ta kapsayıcı dışında çalışıyorsa), sayfa bellek kullanımını okuyamadığını söyler ve işler yalnızca sırayla, birer birer çalışır.
