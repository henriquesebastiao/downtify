---
icon: lucide/life-buoy
---

# Sorun giderme

Sık karşılaşılan sorunlar ve çözümleri. İndirme hatalarının çoğu ilk iki maddeden birine dayanır.

## Açık içerikli bir parça indirilmiyor

**Belirti** — indirme başarısız olur ve kuyruk, parçanın yaş sınırlı olduğuna dair bir mesaj ya da (eski sürümlerde) şuna benzer ham bir hata gösterir:

```
Error: ERROR: [youtube] <id>: Sign in to confirm your age.
This video may be inappropriate for some users.
```

**Neden** — YouTube yaş sınırlı (açık içerikli) parçaları yalnızca oturum açmış yetişkin bir hesaba sunar. Downtify varsayılan olarak anonim indirir; bu yüzden YouTube reddeder.

**Çözüm** — YouTube çerezleri sağlayın: **Ayarlar** (⚙️) → **YouTube çerezleri** → **cookies.txt yükle**. Dosyanın nasıl dışa aktarılacağı için [YouTube çerezleri](features/youtube-cookies.md) sayfasına bakın.

Çerezler yapılandırılmış olduğu halde yine başarısız oluyorsa çerezler eskimiştir ya da hesabın kendisi Google’ın yaş doğrulamasını tamamlamamıştır. Doğrulanmış bir hesapta oturum açmış bir tarayıcıdan yeni bir dosya dışa aktarın ve yeniden yükleyin.

## İndirmeler başarısız oluyor, zaman aşımına uğruyor ya da hiç başlamıyor

**Belirti** — indirmeler görünürde sıradan parçalar için başarısız olur; bazen “Bot olmadığınızı doğrulamak için oturum açın” ya da bir biçim/çıkarma hatasıyla.

**Neden** — YouTube, otomatik saydığı istekleri kısıtlar ve zorlar. Bu, bir VPS’te veya VPN arkasında ev bağlantısına göre çok daha yaygındır.

**Çözüm**, ne sıklıkta işe yaradığına göre sırayla:

1. **Bir `cookies.txt` yükleyin** ([YouTube çerezleri](features/youtube-cookies.md)). Kimliği doğrulanmış bir oturum çok daha seyrek zorlanır. Bu, tek başına en etkili düzeltmedir.
2. **İndirmeler arasına bekleme ekleyin** — **Ayarlar** → *İndirmeler arası bekleme* (5–15 sn deneyin) ve *Eşzamanlı indirmeleri* düşürün. YouTube’u bir anda koca bir çalma listesiyle yormak hız sınırlamasını tetikler.
3. **IPv4’ü zorlayın** — ana makineniz IPv6 duyuruyor ama gerçekte yönlendiremiyorsa `DOWNTIFY_FORCE_IPV4=1` ayarlayın (DNS/`EAI_AGAIN` hataları olarak görünür).
4. **İmajı güncelleyin** — `docker compose pull && docker compose up -d`. YouTube savunmalarını sık değiştirir ve her sürüm daha yeni bir `yt-dlp` getirir.

## Windows / Docker Desktop’ta bir cookies.txt algılanmıyor

**Belirti** — `DOWNTIFY_COOKIES_FILE` ayarlı ama Downtify çerez yokmuş gibi davranıyor.

**Neden** — yol bir *kapsayıcı* yoludur. `C:\Users\me\cookies.txt` gibi bir Windows yolu kapsayıcının içinde bir anlam taşımaz ve değişkenin ona işaret edebilmesi için dosyanın önce bağlanması gerekir.

**Çözüm** — değişkeni tamamen bırakın ve dosyayı **Ayarlar** → **YouTube çerezleri** üzerinden yükleyin. Bu yol bağlama gerektirmez ve her platformda aynı çalışır.

Değişkeni tutmayı tercih ederseniz dosyayı bağlayın ve ana makine yolunu değil, bağlama hedefini gösterin:

```yaml
volumes:
  - ./cookies.txt:/cookies.txt:ro
environment:
  - DOWNTIFY_COOKIES_FILE=/cookies.txt
```

## Çerez yükleme düğmesi soluk

`DOWNTIFY_COOKIES_FILE` ayarlı; bu yüzden o dağıtım kendi çerez dosyasını yönetir ve web arayüzü bilerek salt okunur kalır. Çerezleri arayüzden yönetmek için değişkeni kaldırın (ve kapsayıcıyı yeniden oluşturun).

## Yüklenen çerezler kapsayıcı güncellendikten sonra kayboldu

Yüklenen dosya Downtify’ın veri dizininde (`/data`) bulunur. Bu dizin adlandırılmış bir birim ya da bağlama noktası değilse, kapsayıcı yeniden oluşturulduğunda içindeki her şey — ayarlar ve Çalma Listesi İzleyici veritabanı dahil — kaybolur:

```yaml
volumes:
  - ./downloads:/downloads
  - downtify_data:/data   # ← bunu koruyun
```

## Yüklerken “cookies.txt is invalid”

Downtify dosyayı yüklerken doğrular. Dosya bir **Netscape** çerez deposu olmalıdır: satır başına bir çerez, alanlar sekmeyle ayrılmış, isteğe bağlı `#` yorumlarıyla. JSON dışa aktarımı, bir elektronik tablo ya da kopyalanmış bir `Cookie:` başlığı reddedilir.

Netscape biçiminde dışa aktaran bir tarayıcı eklentisi kullanın ([YouTube çerezleri](features/youtube-cookies.md) sayfasına bakın) ve sekme `youtube.com` üzerindeyken dışa aktarın.

## Bir çalma listesi zaten sahip olduğum parçaları yeniden indiriyor

Downtify otomatik indirilen her parçayı veritabanına kaydeder; bu yüzden dosyaları diskte başka bir yere taşımak yeniden indirmeyi tetiklemez. Bir parça, ancak saatlik bir kontrol dosyasının indirme dizininden gerçekten kaybolduğunu bulduktan sonra yeniden indirilir. [Çalma Listesi İzleyici](features/playlist-monitor.md#how-it-works) sayfasına bakın.

Dosyalar her yeniden başlatmada kayboluyorsa `/downloads` birimi kalıcı değildir — çözüm yukarıdakiyle aynı.

## Bir Spotify mix'i, mix'imde olmayan şarkıları indiriyor

Daily Mix'ler, Haftalık Keşif, Yeni Çıkanlar Radarı ve Spotify'ın diğer "senin için" listeleri şarkılarını yalnızca oturum açmışken sana gösterir. Downtify Spotify'ı hesapsız okur; bu yüzden Spotify'ın oturum açmamış birine gösterdiği sürümü alır ve bu sürümde tamamen farklı şarkılar olabilir. Mix'in şarkılarını Spotify'da kendi çalma listene kopyala ve onu izle. Bkz. [Senin için yapılmış Spotify mix'leri](features/playlist-monitor.md#spotify-mixes-made-for-you).

## Spotify çalma listeleri yüklenmez oluyor

Downtify, Spotify’ın kendi web oynatıcısının yaptığı gibi Spotify’ı oturum açmadan okur. Her istek sorgusunu o oynatıcıdan alınan bir kodla adlandırır ve Spotify bu kodları arada bir değiştirir. Spotify bunlardan birini kabul etmeyi bırakınca (`PersistedQueryNotFound` yanıtını verir) Downtify:

1. `open.spotify.com` adresini açar, oynatıcının betiğini (bir sanatçının tüm diskografisi için de oynatıcının onu yükleyen kısmını) okur ve güncel kodu bulur;
2. isteği bu kodla yeniden gönderir ve kodu `<data>/spotify_hashes.json` içinde saklar; böylece o andan itibaren, yeniden başlatmadan sonra da kullanılır.

Günlükte `Spotify changed the fetchPlaylist query; using its new code …` yazar ve **Spotify** [bildirimi](features/notifications.md) “Fixed by itself” der. Kod araması sorgu başına en fazla 10 dakikada bir yapılır.

Oynatıcıda o sorgu artık hiç yoksa günlükte `Spotify refuses the … query and no new code was found` yazar ve bildirim “Reading Spotify is broken” der. O zaman bir Downtify güncellemesi Spotify’ın değişikliğine uyana kadar Spotify çalma listeleri, takipler ve sanatçı sayfaları başarısız olur. Öğrenilen bir kod yalnızca yerini aldığı yerleşik kodun yerine kullanılır; bu yüzden daha yeni kodlar getiren bir güncelleme onları kullanır.

## Deezer özellikleri çalışmayı bırakıyor

Deezer, Ocak 2027'de hesapsız uygulamaların herkese açık API'sine (`api.deezer.com`) erişimini sonlandıracağını duyurdu. Downtify bu API'yi hesapsız okur. O günden itibaren yerini kendiliğinden başka ücretsiz servisler alır:

- bir albümün parça listesi (**Albümü tamamla** ve Doktor'daki eksik albümler) Apple Music'ten, albüm Apple Music'te yoksa YouTube Music'ten gelir;
- **Sanatçı İzleme Deezer'ı da okur** açık olan bir sanatçı takibi, sanatçının yayınlarını Apple Music'ten okur. Önceden var olan bir takip o güne kadar çıkmış olanları indirmez; derlemeler, canlı albümler ve remiksler takibin yayın türlerine uyar;
- ISRC, Spotify'dan gelen bir şarkı için Spotify'dan, diğerleri için Apple Music'ten gelir; kurallar öncekiyle aynıdır: kesin değilse hiçbiri yazılmaz;
- kendi klibi olmayan bir şarkının 30 saniyelik klibi Apple Music'ten gelir;
- Deemix, Deezer şarkısını kendi Deemix sunucunun aramasıyla bulur.

Şunlar durur, çünkü bir Deezer bağlantısının neyi gösterdiğini ya da bir şarkının Deezer'da ne kadar popüler olduğunu başka hiçbir servis bilmez:

- yapıştırılan Deezer bağlantıları ve izlenen Deezer çalma listeleri (sahip olduğun şarkılar kalır);
- yıldız puanları.

Downtify, Apple Music'e saniyede en fazla bir kez sorar; bu yüzden büyük bir kitaplıkta Doktor'un ilk kontrolü Deezer'a göre daha uzun sürer: albüm başına bir saniyeden biraz fazla.

[Keşfet](features/discover.md), [Finder](features/finder.md) ve [Müzik listeleri](features/charts.md) çalışmaya devam eder. Kendiliğinden geçiş yaparlar: arama, sanatçı sayfaları, benzer sanatçılar ve albümler YouTube Music'ten gelir; Listeler ise tarayıcı dilinin ülkesinde Apple Music'te en çok dinlenenleri, YouTube Music'in en popüler sanatçıları ve çalma listeleriyle birlikte gösterir. YouTube Music'te plak şirketi, tür ve kesin çıkış tarihi yoktur, bu yüzden bir albümde bu satırlar görünmez.

Deezer arka arkaya iki kez oturum açılmasını istediğini söylediğinde Downtify API'sini kapalı sayar. Her sayfanın üstündeki bir uyarı bunu söyler, **Deezer** [bildirimi](features/notifications.md) bir kez gönderilir, bir Deezer bağlantısı artık neden açılmadığını söyler, sanatçı takibi onun yerine Apple Music'i okur ve zamanlanmış yıldız puanı çalıştırmaları bekler. Ardından Downtify Deezer'a saatte bir sorar. Yanıt verir vermez her şey kendiliğinden yeniden başlar ve bildirim "answers again" der.

## “Could not find a YouTube match for '…'”

Ne YouTube Music ne de standart YouTube, eşleştiricinin denetimlerini geçen bir sonuç döndürdü — kaynağa benzeyen başlık, en az bir ortak sanatçı, karaoke/cover/canlı/başka dil sürümü olmama ve Spotify’ınkinin 30 saniye içinde bir süre. [Nasıl çalışır](how-it-works.md#fallback-to-standard-youtube) sayfasına bakın.

Bu genellikle şarkının gerçekten YouTube’da olmadığı ya da çok farklı bir başlık veya sanatçı kredisiyle yüklendiği anlamına gelir. Doğru videoyu kendiniz bulabiliyorsanız, tam o videoyu indirmek için YouTube URL’sini arama çubuğuna yapıştırın.

## İndirilen sesin meta verisi veya kapağı yanlış

Downtify meta verileri Spotify’dan çözümler ve sesi YouTube Music’te eşleştirir. Uyumsuzluk genellikle eşleşmenin bir cover, remix veya canlı sürüme düştüğü anlamına gelir. Bir arama sonucu yerine Spotify’ın **albüm** bağlantısından indirmek, eşleştiriciye çok daha fazla bilgi verir (parça numarası, albüm, yayın türü).

## Hâlâ takıldınız mı?

[github.com/henriquesebastiao/downtify/issues](https://github.com/henriquesebastiao/downtify/issues) adresinde şunlarla bir issue açın:

- Downtify sürümü (kenar çubuğunun altında ve **Ayarlar → Hakkında** içinde görünür),
- hatanın çevresindeki kapsayıcı günlükleri (`docker compose logs downtify`),
- ve çerezlerin yapılandırılıp yapılandırılmadığı.

Bunların hepsini tek seferde vermenin en hızlı yolu: **Ayarlar → Hakkında → Tanılamayı dışa aktar**, sürümü, ayarları ve son günlükleri gizli değerler olmadan içeren bir dosya indirir (bkz. [Tanılamayı dışa aktar](features/diagnostics.md)). Issue’ya ekleyin.
