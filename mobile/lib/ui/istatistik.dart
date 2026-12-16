import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../models/models.dart';
import '../util/format.dart';

/// Motor sonucu (tek ufuk): yön oranı, tipik, Q10–Q90, örnek sayısı, kullanılan tür.
class MotorSonucuKutusu extends StatelessWidget {
  const MotorSonucuKutusu({super.key, required this.sonuc});
  final MotorSonucu sonuc;

  @override
  Widget build(BuildContext context) {
    final tema = Theme.of(context).textTheme;
    final baslik = Text('${sonuc.ufukGun} günlük ufuk (h=${sonuc.ufukGun})', style: tema.titleSmall);
    if (!sonuc.yeterliVeri) {
      return Padding(
        padding: const EdgeInsets.symmetric(vertical: 6),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [baslik, const Text('Yeterli geçmiş veri yok')],
        ),
      );
    }
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 6),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          baslik,
          if (sonuc.yonOrani != null)
            Text('Yükseliş oranı: ${yuzdeOran(sonuc.yonOrani!)}'),
          if (sonuc.tipik != null) Text('Tipik (Q50): ${yuzdeGetiri(sonuc.tipik!)}'),
          if (sonuc.altSinir != null && sonuc.ustSinir != null)
            Text('Aralık (Q10–Q90): ${yuzdeGetiri(sonuc.altSinir!)} ile ${yuzdeGetiri(sonuc.ustSinir!)}'),
          Text('Örnek sayısı: ${sonuc.ornekSayisi}'),
          if (sonuc.kullanilanTur != null)
            Text('Kullanılan tür: ${sonuc.kullanilanTur}${sonuc.ustTurKullanildi ? ' (üst tür)' : ''}'),
        ],
      ),
    );
  }
}

class BenzerOlayListesi extends StatelessWidget {
  const BenzerOlayListesi({super.key, required this.olaylar});
  final List<BenzerOlay> olaylar;

  @override
  Widget build(BuildContext context) {
    if (olaylar.isEmpty) return const Text('Benzer geçmiş olay bulunamadı.');
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        for (final o in olaylar)
          ListTile(
            contentPadding: EdgeInsets.zero,
            dense: true,
            title: Text(o.baslik),
            subtitle: Text([
              tarihGoster(o.tarih),
              if (o.getiri1g != null) '1 gün: ${yuzdeGetiri(o.getiri1g!)}',
              if (o.getiri5g != null) '5 gün: ${yuzdeGetiri(o.getiri5g!)}',
            ].join(' · ')),
            trailing: o.olayId == null ? null : const Icon(Icons.chevron_right),
            onTap: o.olayId == null ? null : () => context.push('/olay/${o.olayId}'),
          ),
      ],
    );
  }
}
