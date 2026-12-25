# UDP oyun bağlantı testi

Bir Luanti oyun sunucusuna **tek bir gerçek oyuncu gibi** bağlanır ve UDP paket kaybını ölçer.
Ham paket yollamaz: bağlantıyı kurar, giriş yapar, haritayı indirir ve oyunun yaptığı gibi her paketi onaylar.

*Joins a Luanti game server as one real player, using the real game protocol, and measures UDP packet loss.*

## Çalıştırma

Yalnızca Python 3.8 veya üstü gerekir, başka kurulum yoktur.

```
python udp_game_test.py SUNUCU_IP 29881
```

Program yazdığınız adrese doğrudan UDP ile bağlanır. Arada tünel veya vekil sunucu kullanmaz. Port yazmazsanız 29881 kullanılır.

macOS ve Linux'ta `python3` yazın. Test yaklaşık 40 saniye sürer.

**Testi iki kez yapın:**

1. Türkiye'den, VPN kapalıyken
2. Yurt dışından (yurt dışındaki bir sunucudan ya da VPN ile)

## Sonucu okuma

En alttaki `RESULT` satırı, bu bilgisayarın yolladığı paketlerin yaklaşık ne kadarının sunucuya ulaştığını gösterir.

```
RESULT: about 100% of our packets reached the server, about 0% were lost
```

Kayıp en çok ilk 15 saniyede görünür. Oyuncu bu sırada haritayı indirir ve saniyede birkaç yüz onay paketi yollar.
Oyuncu yerinde dururken trafik saniyede yaklaşık 20 pakete iner. Bu yüzden sakin anlarda kayıp görünmeyebilir.

**Nasıl ölçülüyor?** Sunucu, onayı gelmeyen paketi yeniden yollar. Tekrar gelen paketlerin oranı, yolda kaybolan onayların oranını verir.
Bu bir tahmindir. Kesin sayı için aynı anda sunucuda da sayın.

## Kesin sayı: sunucuda sayma

Test sürerken sunucuda root olarak çalıştırın (`tcpdump` gerekir):

```
./count_on_server.sh 29881 50
```

Her IP adresi için sunucunun ağ kartına ulaşan paket sayısını yazar.
Bunu testin `Packets sent by this computer` satırıyla karşılaştırın. İki sayı yakınsa kayıp yoktur.
`arrived` belirgin biçimde azsa, paketler sunucuya varmadan önce kaybolmuştur.

## Notlar

- Program her çalıştığında yalnızca bir oyuncu bağlar ve en fazla 5 dakika sürer.
- Sunucunun, adı `Bot` ile başlayan yeni oyuncuları boş şifreyle kabul etmesi gerekir.
- Yalnızca kendi sunucunuzda ya da izniniz olan sunucularda kullanın.
