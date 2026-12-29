# Yansıt

![Yansıt logosu](assets/logo.png)

Pardus ve ETAP için kablosuz ekran yansıtma uygulaması.

**Geliştirici:** Mahsum Akdemir — mahsum.akd@gmail.com

## Kurulum

`release/Yansit.deb` dosyasını indirin. Pardus üzerinde paket kurucuyla açın veya `sudo apt install ./Yansit.deb` komutunu kullanın. Paket amd64 mimarisi içindir. Eksik sistem bağımlılıkları için depo erişimi gerekebilir.

## Kullanım

- Android / Windows: Yansıtmayı başlatın, cihazınızda kablosuz ekran seçeneğini açın. Wi-Fi Direct için ortak modem gerekmez.
- iPhone: AirPlay ekran yansıtmayı kullanın. Uygun ortak yerel ağ gerekir.
- İşiniz bitince oturumu kapatın.

Android görüntü aktarımı ve otomatik ağ geçişi kullanıcı tarafından denenmiştir. Windows, iOS, ses ve farklı ETAP donanımları için doğrulama tamamlanmamıştır.

## Kaynak kodu

`src/` uygulama kodunu ve paket içindeki geliştirme betiklerini, `packaging/` Debian paket kontrol dosyalarını, `third_party/` üçüncü taraf kaynak arşivlerini, yamaları ve lisansları içerir. Kaynaklar mevcut 0.7.2 paketinden çıkarılmıştır. Eski kılavuz ve derleme betikleri önceki sürüm bilgileri içerebilir; yeniden derleme bu arşiv hazırlanırken denenmemiştir.

## Lisans

Üçüncü taraf lisansları `third_party/licenses/` altında korunmuştur. Yansıt uygulamasının kendi lisansı geliştirici tarafından henüz kesinleştirilmemiştir. Kamuya açık dağıtımdan önce lisans ve kaynak dağıtım yükümlülükleri kontrol edilmelidir.
