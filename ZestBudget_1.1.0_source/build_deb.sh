#!/bin/sh
# Paquet « all » : interface GTK 3 (dossier gtk/) et modules communs, avec le Python du système.
set -e
cd "$(dirname "$0")"
rm -rf pkg
mkdir -p pkg/DEBIAN pkg/opt/zestbudget pkg/usr/bin pkg/usr/share/applications \
  pkg/usr/share/icons/hicolor/256x256/apps pkg/usr/share/doc/zestbudget
for m in db echeancier importer virement horsligne maj; do cp $m.py pkg/opt/zestbudget/; done
cp gtk/*.py zestbudget.png pkg/opt/zestbudget/
cp zestbudget.png pkg/usr/share/icons/hicolor/256x256/apps/
cp LICENSE pkg/usr/share/doc/zestbudget/copyright
printf '#!/bin/sh\nexec /usr/bin/python3 /opt/zestbudget/main.py "$@"\n' > pkg/usr/bin/zestbudget
cat > pkg/DEBIAN/control <<EOT
Package: zestbudget
Version: 1.1.0
Architecture: all
Maintainer: Philippe LEVEQUE <ph.leveque@outlook.fr>
Depends: python3, python3-gi, gir1.2-gtk-3.0, librsvg2-common, pkexec | policykit-1
Section: utils
Priority: optional
Description: Gestion de comptes personnels
EOT
cat > pkg/usr/share/applications/zestbudget.desktop <<EOT
[Desktop Entry]
Type=Application
Name=ZestBudget
Icon=zestbudget
Exec=zestbudget
Terminal=false
StartupWMClass=zestbudget
Categories=Office;Finance;
EOT
chmod -R u=rwX,go=rX pkg
chmod 755 pkg/usr/bin/zestbudget
dpkg-deb --build --root-owner-group pkg zestbudget_1.1.0_all.deb
rm -rf pkg
