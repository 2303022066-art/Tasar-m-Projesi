import '../models/models.dart';

/// Aynı gelişmeyi anlatan haberler: listede [ana] görünür, [digerleri] "+N benzer haber" altında.
class HaberGrubu {
  HaberGrubu(this.ana);
  Haber ana;
  final List<Haber> digerleri = [];
}

const _atilan = {
  // İngilizce
  'the', 'and', 'for', 'with', 'from', 'that', 'this', 'its', 'his', 'her', 'are', 'was', 'has',
  'have', 'will', 'after', 'over', 'into', 'amid', 'says', 'said', 'could', 'may', 'than', 'more',
  'but', 'not', 'you', 'who', 'why', 'how', 'what', 'new', 'america', 'american', 'united', 'states',
  // Türkçe
  'için', 'ile', 'bir', 'daha', 'olan', 'son', 'yeni', 'göre', 'kadar', 'sonra', 'ne', 've', 'mi',
};

/// Başlığın ayırt edici kelimeleri; "Federal Reserve" ile "Fed" aynı sayılır. Sondaki site adı
/// ("… – Güncel Haberler, X Haber Portalı") atılır; yoksa aynı sitenin ilgisiz haberleri birleşir.
Set<String> anahtarKelimeler(String baslik) {
  final ilkParca = _kelimeler(baslik.split(RegExp(r'\s[–|-]\s')).first);
  return ilkParca.length >= 4 ? ilkParca : _kelimeler(baslik);
}

Set<String> _kelimeler(String baslik) {
  final metin = baslik
      .replaceAll('İ', 'i')
      .toLowerCase()
      .replaceAll('federal reserve', 'fed')
      .replaceAll(RegExp("['’‘]s?(?![a-zçğıöşü])"), ' ')
      .replaceAll(RegExp("['’‘]"), ' ');
  return RegExp(r'[a-z0-9çğıöşü]+')
      .allMatches(metin)
      .map((m) => m[0]!)
      .where((k) => k.length > 2 && !_atilan.contains(k))
      .map((k) => k.length > 4 && k.endsWith('s') ? k.substring(0, k.length - 1) : k)
      .toSet();
}

/// En az [enAzOrtak] ortak kelime ve kısa başlığın kelimelerinin yarısından fazlası ortaksa benzer.
bool benzerMi(Set<String> a, Set<String> b, {int enAzOrtak = 4, double oran = 0.6}) {
  final kisa = a.length < b.length ? a.length : b.length;
  if (kisa == 0) return false;
  if (a.length == b.length && a.containsAll(b)) return true;
  final ortak = a.intersection(b).length;
  return ortak >= enAzOrtak && ortak / kisa >= oran;
}

/// Yeniden eskiye sıralı listeyi gruplar. Grubun ana haberi en yenisidir; grupta "önemli" bir
/// haber varsa o öne alınır (olay ayrıntısı kaybolmasın). Farklı olaylar birleştirilmez.
List<HaberGrubu> haberleriGrupla(List<Haber> haberler) {
  final gruplar = <(HaberGrubu, Set<String>)>[];
  for (final h in haberler) {
    final k = anahtarKelimeler(h.baslik);
    HaberGrubu? hedef;
    for (final (g, anahtar) in gruplar) {
      // Karşılaştırma hep grubun ilk haberiyle: zincirleme benzerlik ilgisizleri toplamasın.
      final ayriOlaylar = g.ana.olayId != null && h.olayId != null && g.ana.olayId != h.olayId;
      if (!ayriOlaylar && benzerMi(anahtar, k)) {
        hedef = g;
        break;
      }
    }
    if (hedef == null) {
      gruplar.add((HaberGrubu(h), k));
    } else if (h.onemli && !hedef.ana.onemli) {
      hedef.digerleri.insert(0, hedef.ana);
      hedef.ana = h;
    } else {
      hedef.digerleri.add(h);
    }
  }
  return [for (final (g, _) in gruplar) g];
}

final _altin = RegExp(
  r'(?<![a-zçğıöşü])(?:alt[ıi]n(?!da kal)|gold(?!en|man)|bullion|xau)',
  caseSensitive: false,
);

/// "Altın" süzgeci: başlıkta altın geçiyor mu?
bool altinHaberiMi(Haber h) => _altin.hasMatch(h.baslik.replaceAll('İ', 'i'));
