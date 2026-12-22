---
icon: lucide/audio-waveform
---

# Buna benzeyenler

[AudioMuse-AI](https://github.com/NeptuneHub/AudioMuse-AI), kendi çalıştırdığınız ücretsiz bir sunucudur. Navidrome, Jellyfin veya başka bir medya sunucunuzdaki her şarkıyı dinler ve tür etiketlerinde ne yazarsa yazsın hangilerinin birbirine benzediğini bulur. Downtify’a bağladığınızda her şarkının menüsüne **Buna benzeyenler** gelir: kitaplığınızda ona en yakın şarkılardan oluşan, çalabileceğiniz veya çalma listesi olarak kaydedebileceğiniz bir karışım.

Yalnızca zaten sahip olduğunuz müziklerden seçer. Henüz sahip olmadığınız şarkıları bulmak için [Benzerler](similar.md) sayfasını kullanın.

## AudioMuse-AI’yi bağlama

AudioMuse-AI’nin çalışıyor olması ve kitaplığınızın ilk analizini bitirmiş olması gerekir.

1. Yönetici olarak Downtify’da **Ayarlar → Uygulamalar → AudioMuse-AI** bölümünü açın ve **AudioMuse-AI kullan** seçeneğini açın.
2. **AudioMuse-AI URL’si** alanına Downtify sunucusunun ona ulaştığı adresi girin, örneğin `http://audiomuse:8000`.
3. **API belirteci** alanına AudioMuse-AI kurulumundaki belirteci girin. Orada oturum açma kapalıysa boş bırakın.
4. **Bağlantıyı sına** düğmesine basın, ardından kaydedin.

## Karışım oluşturma

Bir şarkının menüsünü açıp **Buna benzeyenler** seçeneğini seçin. Karışım o şarkıyla başlar, ardından en yakından başlayarak diğerleri gelir. **25**, **50** veya **100** şarkı seçin, sonra çalın ya da **Çalma listesi olarak kaydet** düğmesine basın. Kaydedilen karışım sıradan bir çalma listesidir: istediğiniz gibi düzenleyin, kendiliğinden değişmez.

## Bilmekte fayda var

- Oturum açan herkes, hesabının görebildiği şarkılardan karışım oluşturabilir.
- AudioMuse-AI yeni bir şarkıyı ancak bir sonraki analizinden sonra tanır. O zamana kadar Downtify şarkının henüz analiz edilmediğini söyler.
- Downtify, AudioMuse-AI’nin önerdiği şarkıları sanatçı ve başlığa göre bulur. Downtify kitaplığında olmayanlar dışarıda kalır, bu yüzden karışım istediğinizden kısa olabilir.
- Downtify bir şarkının başlığını ve sanatçısını yalnızca kendi AudioMuse-AI sunucunuza gönderir, başka hiçbir yere göndermez. Orada hiçbir şeyi başlatmaz ve değiştirmez.

## API

API referansındaki [`GET /api/library/sounds-like`](../api-reference.md#get-apilibrarysounds-like) bölümüne bakın.
