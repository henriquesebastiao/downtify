---
icon: lucide/file-text
---

# Tanılamayı dışa aktar

**Ayarlar → Hakkında → Tanılamayı dışa aktar**, başka birinin neyin ters gittiğini bulmasına yardım eden tek bir metin dosyası indirir: bir GitHub issue’sunda bakımcı ve diğer kullanıcılar ya da yardım istediğiniz bir yapay zekâ sohbeti (ChatGPT, Claude, Gemini, …). Yalnızca yöneticiler görür.

## Dosyada neler var

- **Sistem**: Downtify, yt-dlp, Python ve ffmpeg sürümleri, işletim sistemi, Docker’da çalışıp çalışmadığı, bellek kullanımı ve sınırı, boş disk alanı, Downtify’ın ne kadar süredir çalıştığı ve kitaplıkta kaç şarkı olduğu.
- **Özellikler**: hangi entegrasyonların açık olduğu (slskd, Navidrome, Deemix, AcoustID, bildirimler, …).
- **Ayarlar**: Ayarlar sayfasındaki her şey ve bildirim ayarları.
- **Ortam**: Downtify’ın okuduğu ortam değişkenleri (`DOWNTIFY_*`, `POSTGRES_*`, `DATABASE_DIR`, `DOWNLOAD_DIR`, …).
- **Son günlük satırları**: günlüğün yaklaşık son 1 MB’ı, en yeniler en altta.

Dosyanın adı `downtify-diagnostics-<date>-<time>.txt` olur. Veritabanı, dinleme geçmişi, hesaplar, `cookies.txt`, yedekler ve müzik asla içinde olmaz.

## Neler kaldırılır

Parolalar, API anahtarları, tokenlar, Discord ve diğer webhook bağlantıları, bot tokenları, çerezler, imzalı bağlantıların imzaları ve e-posta adresleri hem ayarlarda hem günlük satırlarında `<removed>` olur. Hiç ayarlanmamış bir gizli değer boş kalır, böylece doldurulup doldurulmadığı yine de görülür. Downtify üç şekilde denetler: her ayarın adına, gizli değerlerin görünüşüne (`api_key=…`, bir bağlantıdaki `user:password@`, bir e-posta adresi) ve kaydettiğiniz gerçek gizli değerlere, nerede görünürlerse görünsünler.

Sunucu adresleri, kullanıcı adları, klasör yolları ve şarkı, sanatçı ve çalma listesi adları bilerek bırakılır: sorunu açıklayan çoğu zaman bunlardır. Dosya düz metindir, yani paylaşmadan önce istediğinizi silebilirsiniz. Herkese açık bir yerde paylaşmadan önce lütfen okuyun.

## Günlük dosyası

Downtify günlüğünü veri klasöründeki `logs/downtify.log` dosyasına da yazar (Docker’da `/data/logs`); en fazla iki 5 MB dosya tutar ve önce en eskisini siler, böylece yeniden başlatma veya çökme öncesindeki satırlar da kalır. `DOWNTIFY_LOG_LEVEL` ayarını izler. Klasöre yazılamıyorsa Downtify yalnızca terminale yazmaya devam eder ve dosya henüz günlük olmadığını söyler.

## Nasıl kullanılır

- **GitHub issue’su**: dosyayı issue metin kutusuna sürükleyin ve ne yaptığınızı, ne olduğunu yazın.
- **Yapay zekâ sohbeti**: dosyayı ekleyin (veya metnini yapıştırın), sorunu anlatın ve neyin sebep olduğunu sorun.

Ayrıca bkz. [Sorun giderme](../troubleshooting.md).
