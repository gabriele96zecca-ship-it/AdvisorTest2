#!/bin/bash
# Costruisce l'APK senza Android Studio (Ubuntu: aapt apksigner zipalign dalvik-exchange libandroid-23-java).
# Uso: ./costruisci.sh CARTELLA_DI_LAVORO CHIAVE.jks FILE_PASSWORD USCITA.apk
# La cartella di lavoro deve essere nuova. La chiave NON va nel repository.
set -euo pipefail
LAVORO=$(realpath "$1")
CHIAVE=$(realpath "$2")
PASS=$(realpath "$3")
USCITA=$(realpath -m "$4")
cd "$(dirname "$0")"
JAR=/usr/lib/android-sdk/platforms/android-23/android.jar
mkdir "$LAVORO/gen" "$LAVORO/cls"
aapt package -f -m -M AndroidManifest.xml -S res -I "$JAR" -J "$LAVORO/gen" -F "$LAVORO/a.apk" -0 arsc
javac -nowarn -source 8 -target 8 -encoding UTF-8 -bootclasspath "$JAR" -d "$LAVORO/cls" \
  src/it/gabriele/giornata/MainActivity.java "$LAVORO/gen/it/gabriele/giornata/R.java"
dalvik-exchange --dex --min-sdk-version=24 --output="$LAVORO/classes.dex" "$LAVORO/cls"
cd "$LAVORO"
zip -q a.apk classes.dex
zipalign 4 a.apk b.apk
apksigner sign --ks "$CHIAVE" --ks-pass "file:$PASS" --min-sdk-version 24 --v4-signing-enabled false --out "$USCITA" b.apk
