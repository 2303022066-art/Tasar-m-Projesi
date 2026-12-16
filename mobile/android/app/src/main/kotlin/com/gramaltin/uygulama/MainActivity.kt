package com.gramaltin.uygulama

import android.content.Intent
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

// gramaltin://olay/123 ve gramaltin://tahmin derin bağlantılarını Dart'a iletir.
// (Flutter'ın varsayılan derin bağlantı işleyicisi ana makine adını attığı için kapatıldı.)
class MainActivity : FlutterActivity() {
    private var kanal: MethodChannel? = null
    private var ilkBaglanti: String? = null

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        ilkBaglanti = intent?.dataString
        kanal = MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "gramaltin/deeplink").also {
            it.setMethodCallHandler { cagri, sonuc ->
                if (cagri.method == "initialLink") {
                    sonuc.success(ilkBaglanti)
                    ilkBaglanti = null
                } else {
                    sonuc.notImplemented()
                }
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        intent.dataString?.let { kanal?.invokeMethod("link", it) }
    }
}
