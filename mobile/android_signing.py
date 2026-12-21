"""Configure the Flutter generated Kotlin Gradle project for signed release builds."""
import sys
from pathlib import Path
p=Path(sys.argv[1])/'android/app/build.gradle.kts'
s=p.read_text()
assert 'android {' in s and 'signingConfig = signingConfigs.getByName("debug")' in s
s=s.replace('android {','''android {
    signingConfigs {
        create("release") {
            storeFile = file(System.getenv("HLD_KEYSTORE") ?: error("HLD_KEYSTORE missing"))
            storePassword = System.getenv("HLD_STORE_PASSWORD") ?: error("Store password missing")
            keyAlias = System.getenv("HLD_KEY_ALIAS") ?: error("Key alias missing")
            keyPassword = System.getenv("HLD_KEY_PASSWORD") ?: error("Key password missing")
        }
    }''',1).replace('signingConfig = signingConfigs.getByName("debug")','signingConfig = signingConfigs.getByName("release")')
p.write_text(s)
